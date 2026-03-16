"""Downloads, extracts, and installs FiveM server artifact updates."""
from __future__ import annotations
import os
import shutil
import tempfile
import threading
import time
from typing import Callable, Optional


class AutoUpdater:
    def __init__(self, cfg: dict, connection,
                 on_event: Optional[Callable[[str, str], None]] = None,
                 auto_restart_mgr=None):
        self.cfg          = cfg
        self.conn         = connection
        self.on_event     = on_event
        self.auto_restart = auto_restart_mgr
        self._thread: Optional[threading.Thread] = None
        self._cancel      = threading.Event()

    def is_updating(self) -> bool:
        return self._thread is not None and self._thread.is_alive()

    def start_update(self, build: int, url: str) -> None:
        if self.is_updating():
            self._emit("warn", "Update already in progress — skipping duplicate request.")
            return
        self._cancel.clear()
        self._thread = threading.Thread(
            target=self._run, args=(build, url),
            daemon=True, name="AutoUpdater"
        )
        self._thread.start()

    def cancel(self) -> None:
        self._cancel.set()

    # ── Worker ──────────────────────────────────────────────────────────

    def _run(self, build: int, url: str) -> None:
        self._emit("info", f"━━ Auto-update started for build {build} ━━")

        fx_path = self.cfg["server"]["fxserver_path"]

        # 1. Suppress crash-restart
        if self.auto_restart:
            self.auto_restart.suppress_next_stop(grace_sec=600)
            self._emit("info", "Crash-restart suppressed for update window (10 min).")

        # 2. Wait for server to stop
        if self._is_running():
            self._emit("warn",
                "Server is running — waiting up to 5 minutes for graceful stop…")
            deadline = time.time() + 300
            while self._is_running() and time.time() < deadline:
                if self._cancel.is_set():
                    self._emit("warn", "Update cancelled by user.")
                    return
                time.sleep(4)
            if self._is_running():
                self._emit("warn", "Timeout reached — force-stopping server now.")
                from core.server_control import ServerControl
                ok, msg = ServerControl(self.cfg, self.conn).stop()
                self._emit("info" if ok else "error", f"Force stop: {msg}")
                time.sleep(3)

        if self._cancel.is_set():
            self._emit("warn", "Update cancelled.")
            return

        # 3. Download
        self._emit("info", f"Downloading build {build}…")
        tmp_dir  = tempfile.mkdtemp(prefix="fivem_upd_")
        tmp_file = os.path.join(tmp_dir, f"server-{build}.7z")
        try:
            import requests
            with requests.get(
                url, stream=True, timeout=120,
                headers={"User-Agent": "FiveMServerManager/1.0"}
            ) as resp:
                resp.raise_for_status()
                total = int(resp.headers.get("content-length", 0))
                done  = 0
                last_pct = -1
                with open(tmp_file, "wb") as fh:
                    for chunk in resp.iter_content(chunk_size=256 * 1024):
                        if self._cancel.is_set():
                            self._emit("warn", "Update cancelled during download.")
                            return
                        fh.write(chunk)
                        done += len(chunk)
                        if total:
                            pct = done * 100 // total
                            if pct // 10 != last_pct // 10:
                                last_pct = pct
                                self._emit("info",
                                    f"  Downloading… {pct}%  "
                                    f"({done//1024//1024}/{total//1024//1024} MB)")
            size_mb = os.path.getsize(tmp_file) // 1024 // 1024
            self._emit("info", f"Download complete — {size_mb} MB saved.")
        except Exception as exc:
            self._emit("error", f"Download failed: {exc}")
            shutil.rmtree(tmp_dir, ignore_errors=True)
            return

        # 4. Extract
        self._emit("info", f"Extracting to: {fx_path}")
        try:
            import py7zr
            with py7zr.SevenZipFile(tmp_file, mode="r") as arc:
                arc.extractall(path=fx_path)
            self._emit("info", "Extraction complete ✅")
        except ImportError:
            self._emit("error",
                "py7zr not installed! Run: pip install py7zr\n"
                f"The archive is saved at: {tmp_file}")
            return
        except Exception as exc:
            self._emit("error", f"Extraction failed: {exc}")
            return
        finally:
            # Clean up temp dir regardless (but leave file if extraction failed)
            if os.path.exists(tmp_dir):
                shutil.rmtree(tmp_dir, ignore_errors=True)

        # 5. Save build number
        self.cfg["updates"]["last_known_build"] = build
        from core.config import save_config
        save_config(self.cfg)
        self._emit("info", f"Config saved — last known build: {build}.")

        # 6. Start server
        self._emit("info", "Starting FXServer…")
        try:
            from core.server_control import ServerControl
            ok, msg = ServerControl(self.cfg, self.conn).start()
            if ok:
                self._emit("restart", f"✅ Server started successfully after update. {msg}")
            else:
                self._emit("error", f"❌ Server start failed: {msg}")
        except Exception as exc:
            self._emit("error", f"Server start exception: {exc}")

        self._emit("info", f"━━ Auto-update to build {build} complete ━━")

    # ── Helpers ─────────────────────────────────────────────────────────

    def _is_running(self) -> bool:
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

    def _emit(self, kind: str, msg: str) -> None:
        if self.on_event:
            try:
                self.on_event(kind, msg)
            except Exception:
                pass
