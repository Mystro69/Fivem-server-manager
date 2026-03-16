"""Artifact updates tab — check for new builds and optionally install them."""
from __future__ import annotations
from PyQt6.QtWidgets import (
    QWidget, QVBoxLayout, QHBoxLayout, QLabel, QPushButton,
    QGroupBox, QGridLayout, QTextEdit, QComboBox, QCheckBox, QProgressBar,
)
from PyQt6.QtCore import Qt, QThread, pyqtSignal
from PyQt6.QtGui import QTextCursor
from ui.theme import (
    ACCENT, ACCENT2, ACCENT3, TEXT_PRI, TEXT_SEC, BG_PANEL, BG_RAISED, BG_BORDER
)
from ui.widgets import SectionLabel
from core.updater import UpdateChecker, UpdateInfo
from core.config import save_config


class _CheckThread(QThread):
    result = pyqtSignal(object, str)

    def __init__(self, checker):
        super().__init__()
        self._checker = checker

    def run(self):
        info, err = self._checker.check_now()
        self.result.emit(info, err)


class UpdatesTab(QWidget):
    new_build_found = pyqtSignal(object)   # emits UpdateInfo

    def __init__(self, cfg: dict, parent=None):
        super().__init__(parent)
        self.cfg = cfg
        self._checker     = UpdateChecker(cfg, on_update=self._on_bg_update)
        self._updater     = None   # AutoUpdater created on demand
        self._check_thread: _CheckThread | None = None
        self._pending_info: UpdateInfo | None = None
        self._build_ui()
        if self.cfg["updates"].get("auto_check", True):
            self._checker.start()

    # ── UI ──────────────────────────────────────────────────────────────

    def _build_ui(self) -> None:
        root = QVBoxLayout(self)
        root.setContentsMargins(20, 20, 20, 20)
        root.setSpacing(14)

        hdr = QLabel("ARTIFACT UPDATES")
        hdr.setStyleSheet(
            f"color:{ACCENT};font-size:14px;font-weight:bold;letter-spacing:3px;"
        )
        root.addWidget(hdr)

        # ── Current install ──
        info_box = QGroupBox("CURRENT INSTALLATION")
        il = QGridLayout(info_box)
        il.setSpacing(10)
        il.addWidget(QLabel("Install path:"), 0, 0)
        self.lbl_path = QLabel(self.cfg["server"]["fxserver_path"])
        self.lbl_path.setStyleSheet(f"color:{TEXT_SEC};")
        il.addWidget(self.lbl_path, 0, 1)
        il.addWidget(QLabel("Last known build:"), 1, 0)
        self.lbl_current = QLabel(
            str(self.cfg["updates"].get("last_known_build", "—"))
        )
        self.lbl_current.setStyleSheet(f"color:{TEXT_SEC};")
        il.addWidget(self.lbl_current, 1, 1)
        il.addWidget(QLabel("Channel:"), 2, 0)
        self.cmb_channel = QComboBox()
        self.cmb_channel.addItems(["release", "optional", "latest"])
        self.cmb_channel.setCurrentText(
            self.cfg["updates"].get("channel", "release")
        )
        self.cmb_channel.currentTextChanged.connect(self._on_channel_change)
        il.addWidget(self.cmb_channel, 2, 1)
        root.addWidget(info_box)

        # ── Latest build ──
        latest_box = QGroupBox("LATEST ARTIFACT")
        ll = QGridLayout(latest_box)
        ll.setSpacing(10)
        ll.addWidget(QLabel("Latest build:"), 0, 0)
        self.lbl_latest = QLabel("—")
        self.lbl_latest.setStyleSheet(
            f"color:{ACCENT};font-size:16px;font-weight:bold;"
        )
        ll.addWidget(self.lbl_latest, 0, 1)
        ll.addWidget(QLabel("Status:"), 1, 0)
        self.lbl_status = QLabel("Not checked yet")
        self.lbl_status.setStyleSheet(f"color:{TEXT_SEC};")
        ll.addWidget(self.lbl_status, 1, 1)
        ll.addWidget(QLabel("Download URL:"), 2, 0)
        self.lbl_url = QLabel("—")
        self.lbl_url.setStyleSheet(f"color:{TEXT_SEC};font-size:10px;")
        self.lbl_url.setWordWrap(True)
        self.lbl_url.setTextInteractionFlags(
            Qt.TextInteractionFlag.TextSelectableByMouse
        )
        ll.addWidget(self.lbl_url, 2, 1)
        root.addWidget(latest_box)

        # ── Auto-install option ──
        ai_box = QGroupBox("AUTO-INSTALL")
        al = QVBoxLayout(ai_box)
        al.setSpacing(8)
        self.chk_auto_install = QCheckBox(
            "Automatically install update when FXServer is offline"
        )
        self.chk_auto_install.setChecked(
            self.cfg["updates"].get("auto_install", False)
        )
        self.chk_auto_install.toggled.connect(self._on_auto_install_toggle)
        al.addWidget(self.chk_auto_install)

        ai_note = QLabel(
            "ℹ  Requires 7-Zip (https://7-zip.org) or  pip install py7zr  "
            "to be installed. The update will wait for the server to stop, "
            "then download and extract the new artifact automatically."
        )
        ai_note.setStyleSheet(f"color:{TEXT_SEC};font-size:10px;")
        ai_note.setWordWrap(True)
        al.addWidget(ai_note)

        self.progress_bar = QProgressBar()
        self.progress_bar.setVisible(False)
        self.progress_bar.setTextVisible(False)
        self.progress_bar.setMaximum(0)   # indeterminate
        self.progress_bar.setFixedHeight(4)
        self.progress_bar.setStyleSheet(
            f"QProgressBar{{background:{BG_RAISED};border:none;}}"
            f"QProgressBar::chunk{{background:{ACCENT};}}"
        )
        al.addWidget(self.progress_bar)
        root.addWidget(ai_box)

        # ── Buttons ──
        btn_row = QHBoxLayout()
        self.btn_check = QPushButton("⟳  CHECK NOW")
        self.btn_check.setFixedWidth(160)
        self.btn_check.clicked.connect(self._check_now)
        btn_row.addWidget(self.btn_check)

        self.btn_mark = QPushButton("✓  MARK AS KNOWN")
        self.btn_mark.setFixedWidth(180)
        self.btn_mark.setEnabled(False)
        self.btn_mark.clicked.connect(self._mark_known)
        btn_row.addWidget(self.btn_mark)

        self.btn_install_now = QPushButton("⬇  INSTALL NOW")
        self.btn_install_now.setFixedWidth(160)
        self.btn_install_now.setObjectName("success")
        self.btn_install_now.setEnabled(False)
        self.btn_install_now.setToolTip(
            "Manually trigger install (waits for server to stop first)"
        )
        self.btn_install_now.clicked.connect(self._install_now)
        btn_row.addWidget(self.btn_install_now)

        btn_row.addStretch()
        root.addLayout(btn_row)

        # ── Activity log ──
        root.addWidget(SectionLabel("Activity Log"))
        self.log = QTextEdit()
        self.log.setReadOnly(True)
        self.log.setAcceptRichText(True)
        self.log.setMinimumHeight(140)
        self.log.setStyleSheet(
            f"QTextEdit{{background:{BG_RAISED};border:1px solid {BG_BORDER};"
            f"color:{TEXT_SEC};font-size:11px;font-family:Consolas,monospace;}}"
        )
        self.log.document().setDefaultStyleSheet(
            f"body{{color:{TEXT_SEC};font-family:Consolas,monospace;font-size:11px;}}"
        )
        root.addWidget(self.log)
        root.addStretch()
        self._log("info", "Update checker ready.")

    # ── Slots ────────────────────────────────────────────────────────────

    def _on_channel_change(self, channel: str) -> None:
        self.cfg["updates"]["channel"] = channel
        save_config(self.cfg)
        self._log("info", f"Channel changed to: {channel}")

    def _on_auto_install_toggle(self, checked: bool) -> None:
        self.cfg["updates"]["auto_install"] = checked
        save_config(self.cfg)
        self._log("info", f"Auto-install {'enabled' if checked else 'disabled'}.")

    def _check_now(self) -> None:
        if self._check_thread and self._check_thread.isRunning():
            return
        self.btn_check.setEnabled(False)
        self.btn_check.setText("Checking…")
        self._check_thread = _CheckThread(self._checker)
        self._check_thread.result.connect(self._on_check_result)
        self._check_thread.start()

    def _on_check_result(self, info: UpdateInfo | None, err: str) -> None:
        self.btn_check.setEnabled(True)
        self.btn_check.setText("⟳  CHECK NOW")
        if info is None:
            self._log("error", f"Check failed — {err}")
            self.lbl_status.setText(f"❌  {err}")
            self.lbl_status.setStyleSheet(f"color:{ACCENT2};")
            return
        self._apply_info(info)

    def _apply_info(self, info: UpdateInfo) -> None:
        self._pending_info = info
        self.lbl_latest.setText(str(info.build))
        self.lbl_url.setText(info.url)
        if info.is_new:
            self.lbl_status.setText(f"🔔  NEW BUILD AVAILABLE  ({info.build})")
            self.lbl_status.setStyleSheet(f"color:{ACCENT2};font-weight:bold;")
            self.btn_mark.setEnabled(True)
            self.btn_install_now.setEnabled(True)
            self.btn_install_now.setText("⬇  INSTALL NOW")
            self._log("warn", f"New build {info.build} available on '{info.channel}' channel.")
            self._log("info", f"Download: {info.url}")
            self.new_build_found.emit(info)
            if self.cfg["updates"].get("auto_install", False):
                self._log("info", "Auto-install is ON — queuing install.")
                self._start_updater(info)
        else:
            self.lbl_status.setText(f"✅  Up to date  (build {info.build})")
            self.lbl_status.setStyleSheet(f"color:{ACCENT3};font-weight:bold;")
            # Still allow manual install of current version if user wants to re-extract
            self.btn_install_now.setEnabled(True)
            self.btn_install_now.setText("⬇  REINSTALL")
            self.btn_mark.setEnabled(False)
            self._log("info", f"Build {info.build} — up to date.")

    def _mark_known(self) -> None:
        info = self._checker.latest_info
        if info:
            self.cfg["updates"]["last_known_build"] = info.build
            save_config(self.cfg)
            self.lbl_current.setText(str(info.build))
            self.lbl_status.setText("✅  Up to date")
            self.lbl_status.setStyleSheet(
                f"color:{ACCENT3};font-weight:bold;"
            )
            self.btn_mark.setEnabled(False)
            self.btn_install_now.setEnabled(False)
            self._log("info", f"Marked build {info.build} as current.")

    def _install_now(self) -> None:
        info = self._pending_info or self._checker.latest_info
        if info:
            self._start_updater(info)

    def _start_updater(self, info: UpdateInfo) -> None:
        from core.auto_updater import AutoUpdater
        from core.connection import build_connection
        try:
            conn = build_connection(self.cfg)
        except Exception:
            conn = None
        if conn is None:
            self._log("error", "Cannot start updater: no connection.")
            return

        self._updater = AutoUpdater(
            self.cfg, conn,
            on_event=self._on_updater_event
        )
        self._updater.start_update(info.build, info.url)  # build first, url second
        self.progress_bar.setVisible(True)
        self.btn_install_now.setEnabled(False)

    def _on_updater_event(self, kind: str, msg: str) -> None:
        """Called from background thread — dispatch to GUI thread."""
        from PyQt6.QtCore import QTimer
        QTimer.singleShot(0, lambda: self._on_updater_event_gui(kind, msg))

    def _on_updater_event_gui(self, kind: str, msg: str) -> None:
        self._log(kind, msg)
        if kind in ("restart", "error"):
            self.progress_bar.setVisible(False)
            self.btn_install_now.setEnabled(True)
            if kind == "restart":
                new_build = self.cfg["updates"].get("last_known_build", 0)
                self.lbl_current.setText(str(new_build))
                self.lbl_status.setText("✅  Up to date")
                self.lbl_status.setStyleSheet(f"color:{ACCENT3};font-weight:bold;")
                self.btn_mark.setEnabled(False)
                self.btn_install_now.setText("⬇  REINSTALL")
            else:
                self.btn_install_now.setText("⬇  INSTALL NOW")

    def _on_bg_update(self, info: UpdateInfo) -> None:
        """Called from background checker thread."""
        from PyQt6.QtCore import QTimer
        QTimer.singleShot(0, lambda: self._apply_info(info))

    # ── Logging ──────────────────────────────────────────────────────────

    def _log(self, kind: str, msg: str) -> None:
        from datetime import datetime
        ts  = datetime.now().strftime("%H:%M:%S")
        col = {
            "warn":    "#FFB347",
            "error":   ACCENT2,
            "restart": ACCENT3,
            "info":    TEXT_SEC,
        }.get(kind, TEXT_SEC)
        cursor = self.log.textCursor()
        cursor.movePosition(QTextCursor.MoveOperation.End)
        self.log.setTextCursor(cursor)
        self.log.insertHtml(
            f'<span style="color:{TEXT_SEC};">[{ts}]</span>&nbsp;'
            f'<span style="color:{col};">{msg}</span><br>'
        )
        sb = self.log.verticalScrollBar()
        sb.setValue(sb.maximum())

    def stop(self) -> None:
        self._checker.stop()
        if self._updater:
            self._updater.cancel()
