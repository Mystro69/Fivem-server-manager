"""Settings tab — connection, server paths, monitoring, updates, and auto-restart."""
from __future__ import annotations
import os
from PyQt6.QtWidgets import (
    QWidget, QVBoxLayout, QHBoxLayout, QLabel, QPushButton,
    QGroupBox, QGridLayout, QLineEdit, QSpinBox, QComboBox,
    QCheckBox, QFileDialog, QScrollArea, QFrame, QListWidget,
    QListWidgetItem, QInputDialog, QMessageBox,
)
from PyQt6.QtCore import Qt, pyqtSignal
from ui.theme import ACCENT, ACCENT2, ACCENT3, TEXT_PRI, TEXT_SEC, BG_BORDER, BG_PANEL, BG_RAISED
from ui.widgets import SectionLabel
from core.config import save_config


class SettingsTab(QWidget):
    settings_applied = pyqtSignal(dict)

    def __init__(self, cfg: dict, parent=None):
        super().__init__(parent)
        self.cfg = cfg
        self._build_ui()
        self._load_values()

    # ── Build ─────────────────────────────────────────────────────────────

    def _build_ui(self) -> None:
        outer = QVBoxLayout(self)
        outer.setContentsMargins(0, 0, 0, 0)
        scroll = QScrollArea()
        scroll.setWidgetResizable(True)
        scroll.setFrameShape(QFrame.Shape.NoFrame)
        inner = QWidget()
        root = QVBoxLayout(inner)
        root.setContentsMargins(20, 20, 20, 20)
        root.setSpacing(16)
        scroll.setWidget(inner)
        outer.addWidget(scroll)

        title = QLabel("SETTINGS")
        title.setStyleSheet(f"color:{ACCENT};font-size:14px;font-weight:bold;letter-spacing:3px;")
        root.addWidget(title)

        # ── Connection ──────────────────────────────────────────────────
        conn_box = QGroupBox("CONNECTION")
        cl = QGridLayout(conn_box)
        cl.setSpacing(10)

        cl.addWidget(QLabel("Mode:"), 0, 0)
        self.cmb_mode = QComboBox()
        self.cmb_mode.addItems(["local", "ssh"])
        self.cmb_mode.currentTextChanged.connect(self._on_mode_change)
        cl.addWidget(self.cmb_mode, 0, 1)

        self.ssh_widgets = []
        for row, (lbl, attr, echo) in enumerate([
            ("SSH Host:",     "le_ssh_host", False),
            ("SSH Port:",     "le_ssh_port", False),
            ("SSH User:",     "le_ssh_user", False),
            ("SSH Password:", "le_ssh_pass", True),
            ("SSH Key path:", "le_ssh_key",  False),
        ], start=1):
            l = QLabel(lbl)
            le = QLineEdit()
            if echo:
                le.setEchoMode(QLineEdit.EchoMode.Password)
            setattr(self, attr, le)
            cl.addWidget(l, row, 0)
            cl.addWidget(le, row, 1)
            self.ssh_widgets.extend([l, le])

        self.btn_browse_key = QPushButton("Browse…")
        self.btn_browse_key.setFixedWidth(90)
        self.btn_browse_key.clicked.connect(self._browse_key)
        cl.addWidget(self.btn_browse_key, 5, 2)
        self.ssh_widgets.append(self.btn_browse_key)

        self.btn_test = QPushButton("Test Connection")
        self.btn_test.clicked.connect(self._test_connection)
        cl.addWidget(self.btn_test, 6, 0, 1, 2)
        self.lbl_conn_result = QLabel("")
        cl.addWidget(self.lbl_conn_result, 7, 0, 1, 3)
        root.addWidget(conn_box)

        # ── Server Paths ─────────────────────────────────────────────────
        srv_box = QGroupBox("SERVER PATHS")
        sl = QGridLayout(srv_box)
        sl.setSpacing(10)

        sl.addWidget(QLabel("FXServer folder:"), 0, 0)
        self.le_fxpath = QLineEdit()
        self.le_fxpath.textChanged.connect(lambda t: self._validate_path(t, self.lbl_fx_ok, is_dir=True))
        sl.addWidget(self.le_fxpath, 0, 1)
        b1 = QPushButton("Browse…"); b1.setFixedWidth(90)
        b1.clicked.connect(lambda: self._browse_dir(self.le_fxpath))
        sl.addWidget(b1, 0, 2)
        self.lbl_fx_ok = QLabel("")
        sl.addWidget(self.lbl_fx_ok, 0, 3)

        sl.addWidget(QLabel("server.cfg path:"), 1, 0)
        self.le_cfg_path = QLineEdit()
        self.le_cfg_path.textChanged.connect(lambda t: self._validate_path(t, self.lbl_cfg_ok, is_dir=False))
        sl.addWidget(self.le_cfg_path, 1, 1)
        b2 = QPushButton("Browse…"); b2.setFixedWidth(90)
        b2.clicked.connect(lambda: self._browse_file(self.le_cfg_path))
        sl.addWidget(b2, 1, 2)
        self.lbl_cfg_ok = QLabel("")
        sl.addWidget(self.lbl_cfg_ok, 1, 3)

        sl.addWidget(QLabel("txAdmin port:"), 2, 0)
        self.sp_txport = QSpinBox()
        self.sp_txport.setRange(1, 65535)
        sl.addWidget(self.sp_txport, 2, 1)

        sl.addWidget(QLabel("FXServer process name:"), 3, 0)
        self.le_proc_name = QLineEdit()
        sl.addWidget(self.le_proc_name, 3, 1)
        root.addWidget(srv_box)

        # ── Monitoring ───────────────────────────────────────────────────
        mon_box = QGroupBox("MONITORING")
        ml = QGridLayout(mon_box)
        ml.setSpacing(10)
        ml.addWidget(QLabel("Poll interval (sec):"), 0, 0)
        self.sp_poll = QSpinBox(); self.sp_poll.setRange(1, 60)
        ml.addWidget(self.sp_poll, 0, 1)
        ml.addWidget(QLabel("History window (sec):"), 1, 0)
        self.sp_history = QSpinBox(); self.sp_history.setRange(30, 3600)
        ml.addWidget(self.sp_history, 1, 1)
        root.addWidget(mon_box)

        # ── Updates ──────────────────────────────────────────────────────
        upd_box = QGroupBox("ARTIFACT UPDATE CHECKER")
        ul = QGridLayout(upd_box)
        ul.setSpacing(10)
        ul.addWidget(QLabel("Channel:"), 0, 0)
        self.cmb_channel = QComboBox()
        self.cmb_channel.addItems(["release", "optional", "latest"])
        ul.addWidget(self.cmb_channel, 0, 1)
        ul.addWidget(QLabel("Check interval (hours):"), 1, 0)
        self.sp_check_hrs = QSpinBox(); self.sp_check_hrs.setRange(1, 72)
        ul.addWidget(self.sp_check_hrs, 1, 1)
        self.chk_auto_check = QCheckBox("Enable background checks")
        ul.addWidget(self.chk_auto_check, 2, 0, 1, 2)
        note = QLabel("ℹ  Configure auto-install in the Updates tab. Notify-only by default.")
        note.setStyleSheet(f"color:{TEXT_SEC};font-size:10px;")
        note.setWordWrap(True)
        ul.addWidget(note, 3, 0, 1, 3)
        root.addWidget(upd_box)

        # ── Auto-Restart ─────────────────────────────────────────────────
        ar_box = QGroupBox("AUTO-RESTART")
        ar = QVBoxLayout(ar_box)
        ar.setSpacing(10)

        top_row = QHBoxLayout()
        self.chk_ar_enabled = QCheckBox("Enable auto-restart")
        self.chk_ar_enabled.toggled.connect(self._on_ar_toggle)
        top_row.addWidget(self.chk_ar_enabled)
        top_row.addStretch()
        ar.addLayout(top_row)

        # Crash restart
        crash_row = QHBoxLayout()
        self.chk_ar_crash = QCheckBox("Restart on crash / unexpected stop")
        crash_row.addWidget(self.chk_ar_crash)
        crash_row.addStretch()
        crash_row.addWidget(QLabel("Delay (sec):"))
        self.sp_crash_delay = QSpinBox(); self.sp_crash_delay.setRange(1, 120); self.sp_crash_delay.setValue(5)
        crash_row.addWidget(self.sp_crash_delay)
        ar.addLayout(crash_row)

        # Scheduled times
        sched_lbl = QLabel("SCHEDULED RESTART TIMES (HH:MM, 24-hour)")
        sched_lbl.setStyleSheet(f"color:{TEXT_SEC};font-size:10px;letter-spacing:1px;margin-top:6px;")
        ar.addWidget(sched_lbl)

        self.lst_sched = QListWidget()
        self.lst_sched.setFixedHeight(110)
        self.lst_sched.setStyleSheet(
            f"QListWidget {{background:{BG_RAISED};border:1px solid {BG_BORDER};color:{TEXT_PRI};}}"
            f"QListWidget::item:selected {{background:{ACCENT}33;}}"
        )
        ar.addWidget(self.lst_sched)

        sched_btns = QHBoxLayout()
        self.btn_add_sched = QPushButton("＋  Add Time")
        self.btn_add_sched.setFixedWidth(120)
        self.btn_add_sched.clicked.connect(self._add_schedule_time)
        sched_btns.addWidget(self.btn_add_sched)
        self.btn_del_sched = QPushButton("−  Remove")
        self.btn_del_sched.setFixedWidth(100)
        self.btn_del_sched.setObjectName("danger")
        self.btn_del_sched.clicked.connect(self._del_schedule_time)
        sched_btns.addWidget(self.btn_del_sched)
        sched_btns.addStretch()
        ar.addLayout(sched_btns)

        # Warning times
        warn_row = QHBoxLayout()
        warn_row.addWidget(QLabel("Warn players before restart (minutes):"))
        self.le_warn_mins = QLineEdit()
        self.le_warn_mins.setPlaceholderText("e.g. 10, 5, 1")
        self.le_warn_mins.setFixedWidth(200)
        warn_row.addWidget(self.le_warn_mins)
        warn_row.addStretch()
        ar.addLayout(warn_row)

        ar_note = QLabel(
            "ℹ  Warnings are emitted as log events — connect your server's announcement "
            "resource to the manager API to broadcast in-game messages."
        )
        ar_note.setStyleSheet(f"color:{TEXT_SEC};font-size:10px;")
        ar_note.setWordWrap(True)
        ar.addWidget(ar_note)

        # Memory threshold restart
        mem_row = QHBoxLayout()
        self.chk_mem_restart = QCheckBox("Restart when FXServer RAM exceeds:")
        mem_row.addWidget(self.chk_mem_restart)
        self.sp_mem_thresh = QSpinBox()
        self.sp_mem_thresh.setRange(256, 65536)
        self.sp_mem_thresh.setSingleStep(256)
        self.sp_mem_thresh.setSuffix(" MB")
        self.sp_mem_thresh.setValue(4096)
        mem_row.addWidget(self.sp_mem_thresh)
        mem_row.addStretch()
        ar.addLayout(mem_row)

        root.addWidget(ar_box)

        # Initialise AR widget visibility
        self._ar_widgets = [
            self.chk_ar_crash, self.sp_crash_delay,
            self.lst_sched, self.btn_add_sched, self.btn_del_sched,
            self.le_warn_mins, sched_lbl, ar_note,
            self.chk_mem_restart, self.sp_mem_thresh,
        ]

        # ── Apply / Reset ────────────────────────────────────────────────
        btn_row = QHBoxLayout()
        self.btn_apply = QPushButton("✓  APPLY & SAVE")
        self.btn_apply.setObjectName("success")
        self.btn_apply.clicked.connect(self._apply)
        btn_row.addWidget(self.btn_apply)
        self.btn_reset = QPushButton("↺  RESET DEFAULTS")
        self.btn_reset.setObjectName("danger")
        self.btn_reset.clicked.connect(self._reset_defaults)
        btn_row.addWidget(self.btn_reset)
        btn_row.addStretch()
        root.addLayout(btn_row)
        root.addStretch()

    # ── Load / Save ───────────────────────────────────────────────────────

    def _load_values(self) -> None:
        c = self.cfg
        self.cmb_mode.setCurrentText(c["connection"]["mode"])
        self.le_ssh_host.setText(c["connection"]["ssh_host"])
        self.le_ssh_port.setText(str(c["connection"]["ssh_port"]))
        self.le_ssh_user.setText(c["connection"]["ssh_user"])
        self.le_ssh_pass.setText(c["connection"].get("ssh_password", ""))
        self.le_ssh_key.setText(c["connection"].get("ssh_key_path", ""))

        self.le_fxpath.setText(c["server"]["fxserver_path"])
        self.le_cfg_path.setText(c["server"]["server_cfg_path"])
        # Trigger path validators
        self._validate_path(c["server"]["fxserver_path"],   self.lbl_fx_ok,  is_dir=True)
        self._validate_path(c["server"]["server_cfg_path"], self.lbl_cfg_ok, is_dir=False)
        self.sp_txport.setValue(c["server"]["txadmin_port"])
        self.le_proc_name.setText(c["monitoring"]["fxserver_process_name"])

        self.sp_poll.setValue(c["monitoring"]["poll_interval_sec"])
        self.sp_history.setValue(c["monitoring"]["history_seconds"])

        self.cmb_channel.setCurrentText(c["updates"]["channel"])
        self.sp_check_hrs.setValue(c["updates"]["check_interval_hours"])
        self.chk_auto_check.setChecked(c["updates"]["auto_check"])

        ar = c.get("auto_restart", {})
        self.chk_ar_enabled.setChecked(ar.get("enabled", False))
        self.chk_ar_crash.setChecked(ar.get("on_crash", True))
        self.sp_crash_delay.setValue(ar.get("crash_delay_sec", 5))
        self.lst_sched.clear()
        for t in ar.get("scheduled", []):
            self.lst_sched.addItem(t)
        warn_str = ", ".join(str(w) for w in ar.get("warn_minutes", [10, 5, 1]))
        self.le_warn_mins.setText(warn_str)
        self.chk_mem_restart.setChecked(ar.get("memory_restart", False))
        self.sp_mem_thresh.setValue(ar.get("memory_threshold_mb", 4096))

        self._on_mode_change(c["connection"]["mode"])
        self._on_ar_toggle(ar.get("enabled", False))

    def _apply(self) -> None:
        c = self.cfg
        c["connection"]["mode"]         = self.cmb_mode.currentText()
        c["connection"]["ssh_host"]     = self.le_ssh_host.text()
        c["connection"]["ssh_port"]     = int(self.le_ssh_port.text() or 22)
        c["connection"]["ssh_user"]     = self.le_ssh_user.text()
        c["connection"]["ssh_password"] = self.le_ssh_pass.text()
        c["connection"]["ssh_key_path"] = self.le_ssh_key.text()

        c["server"]["fxserver_path"]           = self.le_fxpath.text()
        c["server"]["server_cfg_path"]         = self.le_cfg_path.text()
        c["server"]["txadmin_port"]            = self.sp_txport.value()
        c["monitoring"]["fxserver_process_name"] = self.le_proc_name.text()
        c["monitoring"]["poll_interval_sec"]   = self.sp_poll.value()
        c["monitoring"]["history_seconds"]     = self.sp_history.value()

        c["updates"]["channel"]              = self.cmb_channel.currentText()
        c["updates"]["check_interval_hours"] = self.sp_check_hrs.value()
        c["updates"]["auto_check"]           = self.chk_auto_check.isChecked()

        # Auto-restart
        sched = [self.lst_sched.item(i).text()
                 for i in range(self.lst_sched.count())]
        warn_raw = self.le_warn_mins.text()
        warn_list = []
        for part in warn_raw.split(","):
            part = part.strip()
            if part.isdigit():
                warn_list.append(int(part))

        c["auto_restart"] = {
            "enabled":              self.chk_ar_enabled.isChecked(),
            "on_crash":             self.chk_ar_crash.isChecked(),
            "crash_delay_sec":      self.sp_crash_delay.value(),
            "scheduled":            sched,
            "warn_minutes":         warn_list or [10, 5, 1],
            "memory_restart":       self.chk_mem_restart.isChecked(),
            "memory_threshold_mb":  self.sp_mem_thresh.value(),
        }

        save_config(c)
        self.settings_applied.emit(c)
        self.btn_apply.setText("✓  SAVED!")
        from PyQt6.QtCore import QTimer
        QTimer.singleShot(2000, lambda: self.btn_apply.setText("✓  APPLY & SAVE"))

    def _reset_defaults(self) -> None:
        from core.config import DEFAULT_CONFIG, dict_deep_copy
        self.cfg.update(dict_deep_copy(DEFAULT_CONFIG))
        self._load_values()

    # ── Helpers ───────────────────────────────────────────────────────────

    def _on_mode_change(self, mode: str) -> None:
        for w in self.ssh_widgets:
            w.setVisible(mode == "ssh")

    def _on_ar_toggle(self, enabled: bool) -> None:
        for w in self._ar_widgets:
            w.setEnabled(enabled)

    def _browse_dir(self, le: QLineEdit) -> None:
        path = QFileDialog.getExistingDirectory(self, "Select folder",
               le.text() if os.path.isdir(le.text()) else os.path.expanduser("~"))
        if path:
            le.setText(path)

    def _validate_path(self, text: str, label: QLabel, is_dir: bool) -> None:
        """Show ✅/❌ next to path fields as user types."""
        if not text:
            label.setText("")
            return
        exists = os.path.isdir(text) if is_dir else os.path.isfile(text)
        if exists:
            label.setText("✅")
            label.setStyleSheet(f"color:{ACCENT3};font-size:13px;")
        else:
            label.setText("❌")
            label.setStyleSheet(f"color:{ACCENT2};font-size:13px;")

    def _browse_file(self, le: QLineEdit) -> None:
        start = os.path.dirname(le.text()) if le.text() else os.path.expanduser("~")
        path, _ = QFileDialog.getOpenFileName(self, "Select file", start)
        if path:
            le.setText(path)

    def _browse_key(self) -> None:
        path, _ = QFileDialog.getOpenFileName(self, "Select SSH key")
        if path:
            self.le_ssh_key.setText(path)

    def _add_schedule_time(self) -> None:
        t, ok = QInputDialog.getText(
            self, "Add Restart Time",
            "Enter time in HH:MM (24-hour) format:",
            text="03:00"
        )
        if not ok or not t:
            return
        t = t.strip()
        import re
        if not re.match(r"^\d{2}:\d{2}$", t):
            QMessageBox.warning(self, "Invalid format", "Please use HH:MM format, e.g. 03:00")
            return
        # Avoid duplicates
        existing = [self.lst_sched.item(i).text() for i in range(self.lst_sched.count())]
        if t in existing:
            QMessageBox.information(self, "Duplicate", f"{t} is already in the list.")
            return
        items = sorted(existing + [t])
        self.lst_sched.clear()
        for item in items:
            self.lst_sched.addItem(item)

    def _del_schedule_time(self) -> None:
        selected = self.lst_sched.selectedItems()
        if not selected:
            return
        for item in selected:
            self.lst_sched.takeItem(self.lst_sched.row(item))

    def _test_connection(self) -> None:
        self._apply()
        from core.connection import build_connection, ConnectionError as CE
        try:
            conn = build_connection(self.cfg)
            if hasattr(conn, "connect"):
                conn.connect()
            out, err, rc = conn.run("echo OK")
            if "OK" in out or rc == 0:
                self.lbl_conn_result.setText("✅  Connection successful")
                self.lbl_conn_result.setStyleSheet(f"color:{ACCENT3};")
            else:
                self.lbl_conn_result.setText(f"⚠  Unexpected: {err[:80]}")
                self.lbl_conn_result.setStyleSheet(f"color:{ACCENT2};")
            conn.disconnect()
        except Exception as exc:
            self.lbl_conn_result.setText(f"❌  {exc}")
            self.lbl_conn_result.setStyleSheet(f"color:{ACCENT2};")
