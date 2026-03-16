"""Local and SSH connection abstraction used by all backend modules."""
from __future__ import annotations
import os
import subprocess
import threading
from typing import Optional


class ConnectionError(Exception):
    pass


class LocalConnection:
    """Wraps the local machine – no authentication needed."""

    mode = "local"

    def is_connected(self) -> bool:
        return True

    def run(self, cmd: str, timeout: int = 15) -> tuple[str, str, int]:
        """Returns (stdout, stderr, returncode). Use timeout=None for fire-and-forget."""
        try:
            result = subprocess.run(
                cmd, shell=True, capture_output=True, text=True, timeout=timeout
            )
            return result.stdout, result.stderr, result.returncode
        except subprocess.TimeoutExpired:
            return "", f"Command timed out after {timeout}s", 1

    def disconnect(self) -> None:
        pass


class SSHConnection:
    """Persistent SSH connection with auto-reconnect."""

    mode = "ssh"

    def __init__(self, host: str, port: int, user: str,
                 password: str = "", key_path: str = ""):
        self.host = host
        self.port = port
        self.user = user
        self.password = password
        self.key_path = key_path
        self._client = None
        self._lock = threading.Lock()

    def connect(self) -> None:
        import paramiko
        client = paramiko.SSHClient()
        client.set_missing_host_key_policy(paramiko.AutoAddPolicy())
        kwargs: dict = dict(hostname=self.host, port=self.port,
                            username=self.user, timeout=10)
        if self.key_path:
            kwargs["key_filename"] = self.key_path
        elif self.password:
            kwargs["password"] = self.password
        try:
            client.connect(**kwargs)
            self._client = client
        except Exception as exc:
            raise ConnectionError(f"SSH connect failed: {exc}") from exc

    def is_connected(self) -> bool:
        if self._client is None:
            return False
        transport = self._client.get_transport()
        return transport is not None and transport.is_active()

    def ensure_connected(self) -> None:
        if not self.is_connected():
            self.connect()

    def run(self, cmd: str) -> tuple[str, str, int]:
        with self._lock:
            self.ensure_connected()
            try:
                stdin, stdout, stderr = self._client.exec_command(cmd, timeout=10)
                out = stdout.read().decode("utf-8", errors="replace")
                err = stderr.read().decode("utf-8", errors="replace")
                rc = stdout.channel.recv_exit_status()
                return out, err, rc
            except Exception as exc:
                self._client = None
                raise ConnectionError(f"SSH exec failed: {exc}") from exc

    def disconnect(self) -> None:
        if self._client:
            self._client.close()
            self._client = None


def build_connection(cfg: dict):
    """Factory – returns the right connection object from config."""
    mode = cfg["connection"]["mode"]
    if mode == "local":
        return LocalConnection()
    elif mode == "ssh":
        c = cfg["connection"]
        conn = SSHConnection(
            host=c["ssh_host"],
            port=int(c["ssh_port"]),
            user=c["ssh_user"],
            password=c.get("ssh_password", ""),
            key_path=c.get("ssh_key_path", ""),
        )
        return conn
    else:
        raise ValueError(f"Unknown connection mode: {mode}")
