"""Collects CPU, RAM, and network metrics for the system and FXServer process."""
from __future__ import annotations
import time
import threading
import collections
from dataclasses import dataclass, field
from typing import Optional, Deque


@dataclass
class Snapshot:
    ts: float = field(default_factory=time.time)
    # System-wide
    sys_cpu_pct: float = 0.0
    sys_ram_used_mb: float = 0.0
    sys_ram_total_mb: float = 0.0
    sys_net_sent_kbps: float = 0.0
    sys_net_recv_kbps: float = 0.0
    # FXServer process
    fx_running: bool = False
    fx_pid: Optional[int] = None
    fx_cpu_pct: float = 0.0
    fx_ram_mb: float = 0.0
    fx_threads: int = 0


class MetricsCollector:
    """Polls metrics in a background thread, stores a rolling window."""

    def __init__(self, cfg: dict, connection):
        self.cfg = cfg
        self.conn = connection
        interval = cfg["monitoring"]["poll_interval_sec"]
        history_sec = cfg["monitoring"]["history_seconds"]
        maxlen = max(10, int(history_sec / interval))
        self.history: Deque[Snapshot] = collections.deque(maxlen=maxlen)
        self._stop = threading.Event()
        self._thread: Optional[threading.Thread] = None
        # For rate calculation
        self._prev_net_sent = 0
        self._prev_net_recv = 0
        self._prev_net_ts = 0.0

    # ------------------------------------------------------------------ #
    #  Public API
    # ------------------------------------------------------------------ #

    def start(self) -> None:
        self._stop.clear()
        # Prime psutil cpu_percent so first real reading isn't 0.0
        if self.conn.mode == "local":
            try:
                import psutil
                psutil.cpu_percent(interval=None)
            except Exception:
                pass
        self._thread = threading.Thread(target=self._loop, daemon=True)
        self._thread.start()

    def stop(self) -> None:
        self._stop.set()

    def latest(self) -> Optional[Snapshot]:
        return self.history[-1] if self.history else None

    # ------------------------------------------------------------------ #
    #  Internal
    # ------------------------------------------------------------------ #

    def _loop(self) -> None:
        interval = self.cfg["monitoring"]["poll_interval_sec"]
        while not self._stop.is_set():
            try:
                snap = self._collect()
                self.history.append(snap)
            except Exception:
                pass
            self._stop.wait(interval)

    def _collect(self) -> Snapshot:
        if self.conn.mode == "local":
            return self._collect_local()
        else:
            return self._collect_remote()

    # ---- local (psutil) ---- #
    def _collect_local(self) -> Snapshot:
        import psutil
        snap = Snapshot()
        snap.sys_cpu_pct = psutil.cpu_percent(interval=None)
        vm = psutil.virtual_memory()
        snap.sys_ram_used_mb = vm.used / 1024 / 1024
        snap.sys_ram_total_mb = vm.total / 1024 / 1024

        net = psutil.net_io_counters()
        now = time.time()
        if self._prev_net_ts:
            dt = now - self._prev_net_ts
            snap.sys_net_sent_kbps = (net.bytes_sent - self._prev_net_sent) / 1024 / dt
            snap.sys_net_recv_kbps = (net.bytes_recv - self._prev_net_recv) / 1024 / dt
        self._prev_net_sent = net.bytes_sent
        self._prev_net_recv = net.bytes_recv
        self._prev_net_ts = now

        # FXServer process
        proc_name = self.cfg["monitoring"]["fxserver_process_name"].lower()
        for proc in psutil.process_iter(["pid", "name", "cpu_percent",
                                          "memory_info", "num_threads"]):
            try:
                if proc.info["name"] and proc.info["name"].lower() == proc_name:
                    snap.fx_running = True
                    snap.fx_pid = proc.info["pid"]
                    snap.fx_cpu_pct = proc.info["cpu_percent"] or 0.0
                    mi = proc.info["memory_info"]
                    snap.fx_ram_mb = mi.rss / 1024 / 1024 if mi else 0.0
                    snap.fx_threads = proc.info["num_threads"] or 0
                    break
            except (psutil.NoSuchProcess, psutil.AccessDenied):
                pass
        return snap

    # ---- remote (SSH shell commands) ---- #
    def _collect_remote(self) -> Snapshot:
        snap = Snapshot()
        # CPU
        out, _, rc = self.conn.run(
            "wmic cpu get loadpercentage /value 2>nul || "
            "grep 'cpu ' /proc/stat | awk '{u=$2+$4; t=$2+$3+$4+$5; "
            "print (u/t)*100}'"
        )
        try:
            val = float(out.strip().split("=")[-1])
            snap.sys_cpu_pct = val
        except Exception:
            pass

        # RAM (Windows: wmic, Linux: /proc/meminfo)
        out, _, _ = self.conn.run(
            "wmic OS get FreePhysicalMemory,TotalVisibleMemorySize /value 2>nul"
        )
        lines = {l.split("=")[0].strip(): l.split("=")[1].strip()
                 for l in out.splitlines() if "=" in l}
        try:
            total_kb = float(lines.get("TotalVisibleMemorySize", 0))
            free_kb = float(lines.get("FreePhysicalMemory", 0))
            snap.sys_ram_total_mb = total_kb / 1024
            snap.sys_ram_used_mb = (total_kb - free_kb) / 1024
        except Exception:
            pass

        # FXServer process
        proc_name = self.cfg["monitoring"]["fxserver_process_name"]
        out, _, _ = self.conn.run(
            f'tasklist /FI "IMAGENAME eq {proc_name}" /FO CSV /NH 2>nul'
        )
        for line in out.splitlines():
            if proc_name.lower() in line.lower():
                parts = [p.strip('"') for p in line.split('","')]
                try:
                    snap.fx_running = True
                    snap.fx_pid = int(parts[1])
                    mem_str = parts[4].replace(",", "").replace(" K", "")
                    snap.fx_ram_mb = float(mem_str) / 1024
                except Exception:
                    pass
                break
        return snap
