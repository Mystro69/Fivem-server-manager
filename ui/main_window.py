"""Main application window — hosts all tabs and manages backend lifecycle."""
from __future__ import annotations
from PyQt6.QtWidgets import (
    QMainWindow, QWidget, QVBoxLayout, QHBoxLayout,
    QLabel, QTabWidget, QStatusBar,
)
from PyQt6.QtCore import QTimer

from ui.theme import QSS, ACCENT, BG_PANEL, TEXT_SEC
from ui.tab_dashboard import DashboardTab
from ui.tab_cfg import CfgTab
from ui.tab_resources import ResourcesTab
from ui.tab_updates import UpdatesTab
from ui.tab_settings import SettingsTab
from core.config import load_config, save_config
from core.connection import build_connection
from core.metrics import MetricsCollector
from core.auto_restart import AutoRestartManager

_TAB_DASH      = 0
_TAB_CFG       = 1
_TAB_RESOURCES = 2
_TAB_UPDATES   = 3
_TAB_SETTINGS  = 4


class MainWindow(QMainWindow):
    def __init__(self):
        super().__init__()
        self.cfg           = load_config()
        self._connection   = None
        self._collector: MetricsCollector | None      = None
        self._auto_restart: AutoRestartManager | None = None
        self._badge_pulse  = False
        self._setup_window()
        self._build_ui()
        self._start_backend()
        self._start_timer()

    # ── Window ──────────────────────────────────────────────────────────

    def _setup_window(self) -> None:
        self.setWindowTitle("FiveM Server Manager")
        self.resize(self.cfg["ui"]["window_width"], self.cfg["ui"]["window_height"])
        self.setStyleSheet(QSS)
        self.setMinimumSize(960, 640)

    # ── Build UI ─────────────────────────────────────────────────────────

    def _build_ui(self) -> None:
        central = QWidget()
        self.setCentralWidget(central)
        root = QVBoxLayout(central)
        root.setContentsMargins(0, 0, 0, 0)
        root.setSpacing(0)

        # Top bar
        top_bar = QWidget()
        top_bar.setFixedHeight(48)
        top_bar.setStyleSheet(
            f"background:{BG_PANEL};border-bottom:1px solid #252830;"
        )
        tb = QHBoxLayout(top_bar)
        tb.setContentsMargins(18, 0, 18, 0)

        logo = QLabel("◈ FIVEM MANAGER")
        logo.setStyleSheet(
            f"color:{ACCENT};font-size:14px;font-weight:bold;letter-spacing:3px;"
        )
        tb.addWidget(logo)
        tb.addStretch()

        self.lbl_conn_mode = QLabel("LOCAL")
        self.lbl_conn_mode.setStyleSheet(
            f"color:{TEXT_SEC};font-size:10px;letter-spacing:2px;margin-right:10px;"
        )
        tb.addWidget(self.lbl_conn_mode)

        self.lbl_ar_badge = QLabel(" ↺ AUTO-RESTART ")
        self.lbl_ar_badge.setStyleSheet(
            "background:#1a3a1a;color:#39FF5A;font-size:10px;"
            "font-weight:bold;padding:3px 10px;letter-spacing:1px;margin-right:6px;"
            "border:1px solid #39FF5A22;"
        )
        self.lbl_ar_badge.setVisible(False)
        tb.addWidget(self.lbl_ar_badge)

        self.lbl_update_badge = QLabel("  🔔 UPDATE AVAILABLE  ")
        self.lbl_update_badge.setObjectName("updateBadge")
        self.lbl_update_badge.setVisible(False)
        from PyQt6.QtCore import Qt as _Qt
        self.lbl_update_badge.setCursor(_Qt.CursorShape.PointingHandCursor)
        self.lbl_update_badge.mousePressEvent = lambda e: self.tabs.setCurrentIndex(_TAB_UPDATES)
        tb.addWidget(self.lbl_update_badge)
        root.addWidget(top_bar)

        # Single badge pulse timer
        self._pulse_timer = QTimer(self)
        self._pulse_timer.setInterval(750)
        self._pulse_timer.timeout.connect(self._pulse_badge)

        # Tabs
        self.tabs = QTabWidget()
        self.tabs.setDocumentMode(True)
        root.addWidget(self.tabs)

        self.tab_dash = DashboardTab(self.cfg, self._connection)
        self.tabs.addTab(self.tab_dash, "  DASHBOARD  ")

        self.tab_cfg = CfgTab(self.cfg)
        self.tabs.addTab(self.tab_cfg, "  CFG EDITOR  ")

        self.tab_resources = ResourcesTab(self.cfg)
        self.tabs.addTab(self.tab_resources, "  RESOURCES  ")

        self.tab_updates = UpdatesTab(self.cfg)
        self.tab_updates.new_build_found.connect(self._on_new_build)
        self.tabs.addTab(self.tab_updates, "  UPDATES  ")

        self.tab_settings = SettingsTab(self.cfg)
        self.tab_settings.settings_applied.connect(self._on_settings_applied)
        self.tabs.addTab(self.tab_settings, "  SETTINGS  ")

        # Status bar
        sb = QStatusBar()
        sb.setStyleSheet(
            f"background:{BG_PANEL};color:{TEXT_SEC};font-size:10px;"
            f"border-top:1px solid #252830;"
        )
        self.setStatusBar(sb)
        self.lbl_status = QLabel("Initialising…")
        sb.addWidget(self.lbl_status)

    # ── Backend lifecycle ────────────────────────────────────────────────

    def _start_backend(self) -> None:
        try:
            self._connection = build_connection(self.cfg)
            if hasattr(self._connection, "connect"):
                self._connection.connect()
            mode = self.cfg["connection"]["mode"].upper()
            self.lbl_conn_mode.setText(mode)
            self.lbl_status.setText(f"Connected ({mode})")
        except Exception as exc:
            self.lbl_status.setText(f"⚠ Connection failed: {exc}")
            self._connection = None

        self.tab_dash.set_connection(self._connection)

        if self._collector:
            self._collector.stop()
        if self._connection:
            self._collector = MetricsCollector(self.cfg, self._connection)
            self._collector.start()

        if self._auto_restart:
            self._auto_restart.stop()
            self._auto_restart = None

        ar_cfg = self.cfg.get("auto_restart", {})
        if ar_cfg.get("enabled", False) and self._connection:
            self._auto_restart = AutoRestartManager(
                self.cfg, self._connection,
                on_event=self._on_ar_event,
            )
            self._auto_restart.start()
            self.lbl_ar_badge.setVisible(True)
        else:
            self.lbl_ar_badge.setVisible(False)

        self.tab_dash.set_watchdog(self._auto_restart)

    # ── Timer ────────────────────────────────────────────────────────────

    def _start_timer(self) -> None:
        interval_ms = max(500, self.cfg["monitoring"]["poll_interval_sec"] * 1000)
        self._timer = QTimer(self)
        self._timer.setInterval(interval_ms)
        self._timer.timeout.connect(self._tick)
        self._timer.start()

    def _tick(self) -> None:
        if self._collector:
            snap = self._collector.latest()
            self.tab_dash.refresh(snap)
            if snap:
                pct = (snap.sys_ram_used_mb / max(1, snap.sys_ram_total_mb)) * 100
                self.lbl_status.setText(
                    f"CPU {snap.sys_cpu_pct:.1f}%  │  "
                    f"RAM {snap.sys_ram_used_mb:.0f} MB ({pct:.0f}%)  │  "
                    f"FXServer: {'●' if snap.fx_running else '○'}  "
                    f"PID {snap.fx_pid or '—'}"
                )

    # ── Badge pulse ──────────────────────────────────────────────────────

    def _pulse_badge(self) -> None:
        self._badge_pulse = not self._badge_pulse
        name = "updateBadgePulse" if self._badge_pulse else "updateBadge"
        self.lbl_update_badge.setObjectName(name)
        # Force Qt to re-evaluate the stylesheet for this widget
        self.lbl_update_badge.style().unpolish(self.lbl_update_badge)
        self.lbl_update_badge.style().polish(self.lbl_update_badge)
        self.lbl_update_badge.update()

    # ── Slots ────────────────────────────────────────────────────────────

    def _on_new_build(self, info) -> None:
        self.lbl_update_badge.setVisible(True)
        self.lbl_update_badge.setToolTip(
            f"Build {info.build} available — click to open Updates tab"
        )
        self.tabs.setTabText(_TAB_UPDATES, "  UPDATES ⬆  ")
        self._pulse_timer.start()

    def _on_ar_event(self, etype: str, msg: str) -> None:
        """Called from background threads — must dispatch to GUI thread."""
        # Capture tab_dash at call time to avoid stale ref issues
        dash = self.tab_dash

        def _update():
            self.lbl_status.setText(f"[EVENT] {msg[:120]}")
            try:
                dash.log_event(etype, msg)
            except Exception:
                pass

        QTimer.singleShot(0, _update)

    def _on_settings_applied(self, cfg: dict) -> None:
        self.cfg = cfg
        save_config(cfg)

        cur = self.tabs.currentIndex()

        # Rebuild tabs (highest index first to avoid index shifts)
        self.tabs.removeTab(_TAB_RESOURCES)
        self.tab_resources = ResourcesTab(self.cfg)
        self.tabs.insertTab(_TAB_RESOURCES, self.tab_resources, "  RESOURCES  ")

        self.tabs.removeTab(_TAB_CFG)
        self.tab_cfg = CfgTab(self.cfg)
        self.tabs.insertTab(_TAB_CFG, self.tab_cfg, "  CFG EDITOR  ")

        self.tabs.removeTab(_TAB_DASH)
        self.tab_dash = DashboardTab(self.cfg, self._connection)
        self.tabs.insertTab(_TAB_DASH, self.tab_dash, "  DASHBOARD  ")

        # Update the Updates tab in-place
        self.tab_updates.stop()
        self.tab_updates.cfg = self.cfg
        self.tab_updates.lbl_path.setText(self.cfg["server"]["fxserver_path"])
        self.tab_updates.cmb_channel.blockSignals(True)
        self.tab_updates.cmb_channel.setCurrentText(
            self.cfg["updates"].get("channel", "release")
        )
        self.tab_updates.cmb_channel.blockSignals(False)
        from core.updater import UpdateChecker
        self.tab_updates._checker = UpdateChecker(
            self.cfg, on_update=self.tab_updates._on_bg_update
        )
        if self.cfg["updates"].get("auto_check", True):
            self.tab_updates._checker.start()

        self.tabs.setCurrentIndex(cur)

        self._start_backend()
        self._timer.stop()
        self._start_timer()
        self.tab_dash.set_watchdog(self._auto_restart)

    # ── Cleanup ──────────────────────────────────────────────────────────

    def closeEvent(self, event) -> None:
        self._timer.stop()
        self._pulse_timer.stop()
        if self._collector:
            self._collector.stop()
        if self._auto_restart:
            self._auto_restart.stop()
        self.tab_updates.stop()
        if self._connection:
            self._connection.disconnect()
        self.cfg["ui"]["window_width"]  = self.width()
        self.cfg["ui"]["window_height"] = self.height()
        save_config(self.cfg)
        event.accept()
