"""Start, stop, and restart FXServer locally or over SSH."""
from __future__ import annotations
import os
import subprocess
import time


class ServerControl:
    def __init__(self, cfg: dict, connection):
        self.cfg  = cfg
        self.conn = connection

    # ── Start ─────────────────────────────────────────────────────────────

    def start(self) -> tuple[bool, str]:
        fx_path  = self.cfg["server"]["fxserver_path"]
        cfg_path = self.cfg["server"]["server_cfg_path"]

        # cwd must be the folder that contains server.cfg so that relative
        # exec directives (exec "permissions.cfg" etc.) resolve correctly.
        server_data_dir = os.path.dirname(os.path.abspath(cfg_path)) if cfg_path else fx_path

        if self.conn.mode == "local":
            exe = os.path.join(fx_path, "FXServer.exe")
            if not os.path.isfile(exe):
                return False, f"FXServer.exe not found at: {exe}"
            if cfg_path and not os.path.isfile(cfg_path):
                return False, f"server.cfg not found at: {cfg_path}"
            try:
                flags = subprocess.CREATE_NEW_CONSOLE if os.name == "nt" else 0
                subprocess.Popen(
                    [exe, "+exec", os.path.basename(cfg_path)],
                    cwd=server_data_dir,
                    creationflags=flags,
                )
                return True, f"FXServer started (cwd: {server_data_dir})"
            except Exception as exc:
                return False, str(exc)
        else:
            exe = fx_path.rstrip("/\\") + "/FXServer.exe"
            cfg_name = os.path.basename(cfg_path) if cfg_path else "server.cfg"
            cmd = f'cd /d "{server_data_dir}" && start "" "{exe}" +exec "{cfg_name}"'
            out, err, rc = self.conn.run(cmd)
            return (True, "FXServer start command sent via SSH.") if rc == 0 \
                   else (False, err or "Unknown SSH error")

    # ── Stop ──────────────────────────────────────────────────────────────

    def stop(self) -> tuple[bool, str]:
        proc = self.cfg["monitoring"]["fxserver_process_name"]
        if self.conn.mode == "local":
            out, err, rc = _local(f'taskkill /F /IM "{proc}"')
        else:
            out, err, rc = self.conn.run(f'taskkill /F /IM "{proc}"')
        return (True, f"{proc} stopped.") if rc == 0 \
               else (False, err or out or "Process not found or already stopped.")

    # ── Restart ───────────────────────────────────────────────────────────

    def restart(self) -> tuple[bool, str]:
        ok, msg = self.stop()
        if not ok and "not found" not in msg.lower() and "not running" not in msg.lower():
            return False, f"Stop failed: {msg}"
        time.sleep(2.0)
        return self.start()


def _local(cmd: str) -> tuple[str, str, int]:
    r = subprocess.run(cmd, shell=True, capture_output=True, text=True, timeout=10)
    return r.stdout, r.stderr, r.returncode
