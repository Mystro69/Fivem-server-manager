"""Watchdog that monitors FXServer and triggers restarts on crash, schedule, or memory threshold."""
from __future__ import annotations
import threading
import time
from typing import Callable, Optional
from datetime import datetime


class AutoRestartManager:
    def __init__(self, cfg: dict, connection,
                 on_event: Optional[Callable[[str, str], None]] = None):
        self.cfg       = cfg
        self.conn      = connection
        self.on_event  = on_event
        self._stop     = threading.Event()
        self._thread: Optional[threading.Thread] = None
        self._last_running: Optional[bool] = None
        self._first_seen_running_at: float = 0.0
        self._fired_today: set[str] = set()
        self._warned:      set[str] = set()
        self._suppress_until = 0.0
        self._lock = threading.Lock()

    # ── Public ──────────────────────────────────────────────────────────

    def start(self) -> None:
        self._stop.clear()
        self._last_running = None   # reset so first tick doesn't false-fire
        self._first_seen_running_at: float = 0.0   # timestamp when we first saw it running
        self._thread = threading.Thread(
            target=self._loop, daemon=True, name="AutoRestart"
        )
        self._thread.start()

    def stop(self) -> None:
        self._stop.set()

    def is_running(self) -> bool:
        return self._thread is not None and self._thread.is_alive()

    def suppress_next_stop(self, grace_sec: int = 90) -> None:
        """
        Call before any intentional stop/restart command so crash detection
        is suppressed for grace_sec seconds.
        """
        with self._lock:
            self._suppress_until = time.time() + grace_sec

    # ── Internal ────────────────────────────────────────────────────────

    def _loop(self) -> None:
        # Short initial wait so the app finishes starting
        self._stop.wait(8)
        while not self._stop.is_set():
            try:
                ar = self.cfg.get("auto_restart", {})
                if ar.get("enabled", False):
                    self._tick(ar)
            except Exception as exc:
                self._emit("error", f"AutoRestart error: {exc}")
            self._stop.wait(10)

    def _tick(self, ar: dict) -> None:
        now  = datetime.now()
        hhmm = now.strftime("%H:%M")

        # Reset daily tracking at midnight
        if hhmm == "00:00":
            self._fired_today.clear()
            self._warned.clear()

        fx_running = self._is_fx_running()

        # ── Crash detection ──────────────────────────────────────────────
        if ar.get("on_crash", False):
            if fx_running and not self._first_seen_running_at:
                # First time we see it running — record timestamp
                self._first_seen_running_at = time.time()

            if self._last_running is True and fx_running is False:
                with self._lock:
                    suppressed = time.time() < self._suppress_until
                # Require server to have been up for at least 20s before crash detection fires
                min_uptime = self._first_seen_running_at > 0 and \
                             (time.time() - self._first_seen_running_at) > 20
                if suppressed:
                    self._emit("info",
                        "FXServer stopped — intentional stop detected, skipping crash-restart.")
                elif not min_uptime:
                    self._emit("info",
                        "FXServer not seen running long enough — skipping crash-restart.")
                else:
                    delay = int(ar.get("crash_delay_sec", 5))
                    self._emit("warn",
                        f"FXServer crash detected — restarting in {delay}s…")
                    self._stop.wait(delay)
                    if not self._stop.is_set():
                        self.suppress_next_stop(90)
                        self._first_seen_running_at = 0.0   # reset uptime tracking
                        self._do_restart("crash recovery")

            if not fx_running:
                self._first_seen_running_at = 0.0  # reset when not running
            self._last_running = fx_running

        # ── Memory threshold ─────────────────────────────────────────────
        if ar.get("memory_restart", False) and fx_running:
            threshold = int(ar.get("memory_threshold_mb", 4096))
            ram = self._get_fx_ram()
            if ram > 0 and ram > threshold:
                self._emit("warn",
                    f"RAM {ram:.0f} MB > {threshold} MB — restarting…")
                self.suppress_next_stop(90)
                self._do_restart(f"memory threshold ({ram:.0f} MB)")

        # ── Scheduled restarts ───────────────────────────────────────────
        scheduled: list[str] = ar.get("scheduled", [])
        warn_minutes: list[int] = ar.get("warn_minutes", [10, 5, 1])

        for sched_time in scheduled:
            if not isinstance(sched_time, str) or ":" not in sched_time:
                continue
            try:
                sh, sm = map(int, sched_time.split(":"))
            except ValueError:
                continue
            target_min  = sh * 60 + sm
            current_min = now.hour * 60 + now.minute

            # Warnings
            for wm in warn_minutes:
                key = f"{sched_time}:warn{wm}"
                if key not in self._warned and (target_min - current_min) == wm:
                    self._emit("warn",
                        f"⚠ Server restart in {wm} minute(s) (scheduled {sched_time})")
                    self._warned.add(key)

            # Fire restart
            if hhmm == sched_time and sched_time not in self._fired_today:
                self._fired_today.add(sched_time)
                self.suppress_next_stop(90)
                self._do_restart(f"scheduled at {sched_time}")

    # ── Helpers ─────────────────────────────────────────────────────────

    def _do_restart(self, reason: str) -> None:
        self._emit("restart", f"Restarting FXServer — {reason}")
        try:
            from core.server_control import ServerControl
            ctrl = ServerControl(self.cfg, self.conn)
            ok, msg = ctrl.restart()
            self._emit("info" if ok else "error",
                       f"{'✅' if ok else '❌'} Restart {('succeeded' if ok else 'failed')}: {msg}")
        except Exception as exc:
            self._emit("error", f"Restart exception: {exc}")

    def _is_fx_running(self) -> bool:
        proc = self.cfg["monitoring"].get("fxserver_process_name", "FXServer.exe")
        try:
            if self.conn.mode == "local":
                import psutil
                for p in psutil.process_iter(["name"]):
                    if (p.info["name"] or "").lower() == proc.lower():
                        return True
                return False
            out, _, _ = self.conn.run(
                f'tasklist /FI "IMAGENAME eq {proc}" /FO CSV /NH 2>nul'
            )
            return proc.lower() in out.lower()
        except Exception:
            return False

    def _get_fx_ram(self) -> float:
        proc = self.cfg["monitoring"].get("fxserver_process_name", "FXServer.exe")
        try:
            if self.conn.mode == "local":
                import psutil
                for p in psutil.process_iter(["name", "memory_info"]):
                    if (p.info["name"] or "").lower() == proc.lower():
                        mi = p.info["memory_info"]
                        return mi.rss / 1024 / 1024 if mi else 0.0
        except Exception:
            pass
        return 0.0

    def _emit(self, etype: str, msg: str) -> None:
        if self.on_event:
            try:
                self.on_event(etype, msg)
            except Exception:
                pass
