"""Dashboard tab — real-time resource charts, server controls, and event log."""
from __future__ import annotations
import time
from datetime import datetime
from PyQt6.QtWidgets import (
    QWidget, QVBoxLayout, QHBoxLayout, QLabel, QGridLayout,
    QPushButton, QTextEdit, QScrollArea, QSizePolicy, QFrame,
)
from PyQt6.QtCore import Qt, QTimer
import pyqtgraph as pg
from pyqtgraph import SignalProxy

from core.metrics import Snapshot
from ui.theme import (
    BG_PANEL, BG_RAISED, BG_BORDER,
    ACCENT, ACCENT2, ACCENT3, TEXT_PRI, TEXT_SEC,
    CHART_CPU, CHART_RAM, CHART_NET_S, CHART_NET_R,
    CHART_FX_CPU, CHART_FX_RAM,
)
from ui.widgets import StatCard, SectionLabel, StatusDot

pg.setConfigOption("background", BG_PANEL)
pg.setConfigOption("foreground", TEXT_SEC)

# Minimum chart size — ensures plots are always readable
_PLOT_MIN_H = 180
_PLOT_MIN_W = 260


def _make_plot(title: str, y_label: str, y_max: float = 100) -> pg.PlotWidget:
    pw = pg.PlotWidget()
    pw.setTitle(title, color=TEXT_SEC, size="9pt")
    pw.setLabel("left",   y_label,       color=TEXT_SEC)
    pw.setLabel("bottom", "seconds ago", color=TEXT_SEC)
    pw.setYRange(0, y_max)
    pw.showGrid(x=False, y=True, alpha=0.15)
    pw.getAxis("left").setTextPen(TEXT_SEC)
    pw.getAxis("bottom").setTextPen(TEXT_SEC)
    pw.setMinimumHeight(_PLOT_MIN_H)
    pw.setMinimumWidth(_PLOT_MIN_W)
    pw.setSizePolicy(QSizePolicy.Policy.Expanding, QSizePolicy.Policy.Expanding)
    pw.setMouseEnabled(x=False, y=False)
    pw.getPlotItem().hideButtons()
    pw.getPlotItem().setMenuEnabled(False)
    return pw


class _Tooltip(pg.TextItem):
    def __init__(self):
        super().__init__(
            text="", anchor=(0, 1),
            fill=pg.mkBrush(BG_RAISED + "EE"),
            border=pg.mkPen(ACCENT, width=1),
        )
        self.setZValue(100)
        self.hide()


class DashboardTab(QWidget):
    def __init__(self, cfg: dict, connection=None, parent=None):
        super().__init__(parent)
        self.cfg = cfg
        self.connection = connection
        self._maxlen = max(10, int(
            cfg["monitoring"]["history_seconds"] /
            max(1, cfg["monitoring"]["poll_interval_sec"])
        ))
        self._ts:       list[float] = []
        self._sys_cpu:  list[float] = []
        self._sys_ram:  list[float] = []
        self._sys_net_s: list[float] = []
        self._sys_net_r: list[float] = []
        self._fx_cpu:   list[float] = []
        self._fx_ram:   list[float] = []
        self._fx_start_ts: float | None = None
        self._fx_was_running = False
        self._proxies: list = []
        self._watchdog = None
        self._build_ui()

    # ── UI ───────────────────────────────────────────────────────────────

    def _build_ui(self) -> None:
        # Outer layout — fixed header + scrollable chart area + fixed log
        outer = QVBoxLayout(self)
        outer.setContentsMargins(0, 0, 0, 0)
        outer.setSpacing(0)

        # ── Fixed top section (header, controls, KPI cards) ──────────────
        top_widget = QWidget()
        top_widget.setStyleSheet(f"background:{BG_PANEL};")
        top = QVBoxLayout(top_widget)
        top.setContentsMargins(16, 12, 16, 8)
        top.setSpacing(8)

        # Header row
        hdr = QHBoxLayout()
        lbl = QLabel("RESOURCE MONITOR")
        lbl.setStyleSheet(
            f"color:{ACCENT};font-size:14px;font-weight:bold;letter-spacing:3px;"
        )
        hdr.addWidget(lbl)
        hdr.addStretch()
        self.lbl_uptime = QLabel("UPTIME  —")
        self.lbl_uptime.setStyleSheet(
            f"color:{TEXT_SEC};font-size:11px;margin-right:14px;"
        )
        hdr.addWidget(self.lbl_uptime)
        self.fx_status = StatusDot()
        self.fx_status.set_unknown("FXServer: detecting…")
        hdr.addWidget(self.fx_status)
        top.addLayout(hdr)

        # Server control buttons
        ctrl = QHBoxLayout()
        ctrl.setSpacing(8)
        ctrl_lbl = QLabel("SERVER:")
        ctrl_lbl.setStyleSheet(
            f"color:{TEXT_SEC};font-size:10px;letter-spacing:1px;"
        )
        ctrl.addWidget(ctrl_lbl)
        self.btn_start   = QPushButton("▶  START")
        self.btn_restart = QPushButton("↺  RESTART")
        self.btn_stop    = QPushButton("■  STOP")
        self.btn_stop.setObjectName("danger")
        for btn in (self.btn_start, self.btn_restart, self.btn_stop):
            btn.setFixedHeight(28)
            btn.setFixedWidth(110)
            ctrl.addWidget(btn)
        self.lbl_ctrl = QLabel("")
        self.lbl_ctrl.setStyleSheet(
            f"color:{TEXT_SEC};font-size:10px;margin-left:8px;"
        )
        ctrl.addWidget(self.lbl_ctrl)
        ctrl.addStretch()
        top.addLayout(ctrl)
        self.btn_start.clicked.connect(lambda: self._do_action("start"))
        self.btn_restart.clicked.connect(lambda: self._do_action("restart"))
        self.btn_stop.clicked.connect(lambda: self._do_action("stop"))

        # KPI cards
        card_row = QHBoxLayout()
        card_row.setSpacing(8)
        self.card_cpu    = StatCard("SYS CPU",  "%",    CHART_CPU)
        self.card_ram    = StatCard("SYS RAM",  "MB",   CHART_RAM)
        self.card_net_s  = StatCard("NET ↑",    "KB/s", CHART_NET_S)
        self.card_net_r  = StatCard("NET ↓",    "KB/s", CHART_NET_R)
        self.card_fx_cpu = StatCard("FX CPU",   "%",    CHART_FX_CPU)
        self.card_fx_ram = StatCard("FX RAM",   "MB",   CHART_FX_RAM)
        for c in (self.card_cpu, self.card_ram, self.card_net_s,
                  self.card_net_r, self.card_fx_cpu, self.card_fx_ram):
            card_row.addWidget(c)
        top.addLayout(card_row)
        outer.addWidget(top_widget)

        # ── Scrollable chart area ─────────────────────────────────────────
        scroll = QScrollArea()
        scroll.setWidgetResizable(True)
        scroll.setFrameShape(QFrame.Shape.NoFrame)
        scroll.setHorizontalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAlwaysOff)
        scroll.setVerticalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAsNeeded)

        chart_widget = QWidget()
        chart_widget.setStyleSheet(f"background:{BG_PANEL};")
        charts = QVBoxLayout(chart_widget)
        charts.setContentsMargins(16, 8, 16, 8)
        charts.setSpacing(8)

        # System charts
        charts.addWidget(SectionLabel("System Resources"))
        sg = QGridLayout()
        sg.setSpacing(8)

        self.plot_cpu = _make_plot("CPU Usage", "% CPU", 100)
        self.curve_cpu = self.plot_cpu.plot(
            pen=pg.mkPen(CHART_CPU, width=2),
            fillLevel=0, brush=pg.mkBrush(CHART_CPU + "22")
        )
        self._hook_tooltip(self.plot_cpu, self.curve_cpu, "CPU", "%")
        sg.addWidget(self.plot_cpu, 0, 0)

        self.plot_ram = _make_plot("RAM Usage", "MB", 1)
        self.curve_ram = self.plot_ram.plot(
            pen=pg.mkPen(CHART_RAM, width=2),
            fillLevel=0, brush=pg.mkBrush(CHART_RAM + "22")
        )
        self._hook_tooltip(self.plot_ram, self.curve_ram, "RAM", "MB")
        sg.addWidget(self.plot_ram, 0, 1)

        self.plot_net = _make_plot("Network I/O", "KB/s", 1)
        self.curve_net_s = self.plot_net.plot(
            pen=pg.mkPen(CHART_NET_S, width=2), name="↑ Sent"
        )
        self.curve_net_r = self.plot_net.plot(
            pen=pg.mkPen(CHART_NET_R, width=2), name="↓ Recv"
        )
        self.plot_net.addLegend(offset=(10, 10)).setLabelTextColor(TEXT_SEC)
        self._hook_tooltip(
            self.plot_net, self.curve_net_s,
            "↑ Sent", "KB/s", self.curve_net_r, "↓ Recv"
        )
        sg.addWidget(self.plot_net, 1, 0, 1, 2)
        charts.addLayout(sg)

        # FXServer charts
        charts.addWidget(SectionLabel("FXServer Process"))
        fg = QGridLayout()
        fg.setSpacing(8)

        self.plot_fx_cpu = _make_plot("FXServer CPU", "% CPU", 100)
        self.curve_fx_cpu = self.plot_fx_cpu.plot(
            pen=pg.mkPen(CHART_FX_CPU, width=2),
            fillLevel=0, brush=pg.mkBrush(CHART_FX_CPU + "22")
        )
        self._hook_tooltip(self.plot_fx_cpu, self.curve_fx_cpu, "FX CPU", "%")
        fg.addWidget(self.plot_fx_cpu, 0, 0)

        self.plot_fx_ram = _make_plot("FXServer RAM", "MB", 1)
        self.curve_fx_ram = self.plot_fx_ram.plot(
            pen=pg.mkPen(CHART_FX_RAM, width=2),
            fillLevel=0, brush=pg.mkBrush(CHART_FX_RAM + "22")
        )
        self._hook_tooltip(self.plot_fx_ram, self.curve_fx_ram, "FX RAM", "MB")
        fg.addWidget(self.plot_fx_ram, 0, 1)
        charts.addLayout(fg)
        charts.addStretch()

        scroll.setWidget(chart_widget)
        outer.addWidget(scroll, stretch=1)

        # ── Fixed bottom: event log ───────────────────────────────────────
        log_widget = QWidget()
        log_widget.setStyleSheet(
            f"background:{BG_PANEL};border-top:1px solid {BG_BORDER};"
        )
        log_layout = QVBoxLayout(log_widget)
        log_layout.setContentsMargins(16, 6, 16, 8)
        log_layout.setSpacing(4)
        log_layout.addWidget(SectionLabel("Event Log"))
        self.event_log = QTextEdit()
        self.event_log.setReadOnly(True)
        self.event_log.setAcceptRichText(True)
        self.event_log.setFixedHeight(100)
        self.event_log.setStyleSheet(
            f"QTextEdit{{background:{BG_RAISED};border:1px solid {BG_BORDER};"
            f"color:{TEXT_SEC};font-size:10px;font-family:Consolas,monospace;}}"
        )
        self.event_log.document().setDefaultStyleSheet(
            f"body{{color:{TEXT_SEC};font-family:Consolas,monospace;font-size:10px;}}"
        )
        log_layout.addWidget(self.event_log)
        outer.addWidget(log_widget)

    # ── Tooltip ──────────────────────────────────────────────────────────

    def _hook_tooltip(self, plot, curve, label, unit,
                      extra_curve=None, extra_label="") -> None:
        vline = pg.InfiniteLine(
            angle=90, movable=False,
            pen=pg.mkPen(ACCENT, width=1, style=Qt.PenStyle.DashLine)
        )
        tip = _Tooltip()
        plot.addItem(vline, ignoreBounds=True)
        plot.addItem(tip)
        vline.hide()

        scene_rect = plot.sceneBoundingRect

        def _moved(evt):
            pos = evt[0]
            if not scene_rect().contains(pos):
                vline.hide(); tip.hide(); return
            mp = plot.getPlotItem().vb.mapSceneToView(pos)
            xd, yd = curve.getData()
            if xd is None or len(xd) < 2:
                return
            span = xd[-1] - xd[0]
            if span == 0:
                return
            idx = int((mp.x() - xd[0]) / span * (len(xd) - 1))
            idx = max(0, min(idx, len(xd) - 1))
            real_ts = time.time() + xd[idx]
            dt_str  = datetime.fromtimestamp(real_ts).strftime("%Y-%m-%d  %H:%M:%S")
            text    = f" {dt_str}\n {label}: {yd[idx]:.2f} {unit}"
            if extra_curve is not None:
                _, yd2 = extra_curve.getData()
                if yd2 is not None and idx < len(yd2):
                    text += f"\n {extra_label}: {yd2[idx]:.2f} {unit}"
            tip.setText(text)
            x_frac = idx / max(1, len(xd) - 1)
            vb     = plot.getPlotItem().vb.viewRange()
            y_span = vb[1][1] - vb[1][0]
            y_frac = (yd[idx] - vb[1][0]) / max(y_span, 1e-9)
            tip.setAnchor((1 if x_frac > 0.72 else 0,
                           0 if y_frac > 0.72 else 1))
            tip.setPos(xd[idx], yd[idx])
            tip.show()
            vline.setPos(xd[idx])
            vline.show()

        proxy = SignalProxy(plot.scene().sigMouseMoved, rateLimit=30, slot=_moved)
        try:
            plot.scene().sigMouseLeave.connect(
                lambda *a: (vline.hide(), tip.hide())
            )
        except AttributeError:
            pass
        self._proxies.append(proxy)

    # ── Server controls ──────────────────────────────────────────────────

    def set_connection(self, connection) -> None:
        self.connection = connection

    def set_watchdog(self, watchdog) -> None:
        self._watchdog = watchdog

    def _do_action(self, action: str) -> None:
        if self.connection is None:
            self._ctrl_msg("⚠ No connection configured", ACCENT2)
            return
        if action in ("stop", "restart") and self._watchdog is not None:
            self._watchdog.suppress_next_stop(grace_sec=90)
        from core.server_control import ServerControl
        self._ctrl_msg(f"Sending {action}…", TEXT_SEC)
        ctrl = ServerControl(self.cfg, self.connection)
        fn   = {"start": ctrl.start, "stop": ctrl.stop,
                "restart": ctrl.restart}[action]
        ok, msg = fn()
        color = ACCENT3 if ok else ACCENT2
        self._ctrl_msg(("✅ " if ok else "❌ ") + msg[:90], color)
        self.log_event("info" if ok else "error",
                       f"Server {action}: {msg[:120]}")
        QTimer.singleShot(5000, lambda: self._ctrl_msg("", TEXT_SEC))

    def _ctrl_msg(self, text: str, color: str) -> None:
        self.lbl_ctrl.setText(text)
        self.lbl_ctrl.setStyleSheet(
            f"color:{color};font-size:10px;margin-left:8px;"
        )

    # ── Event log ────────────────────────────────────────────────────────

    def log_event(self, kind: str, msg: str) -> None:
        """Thread-safe log entry. Marshals to GUI thread via QTimer."""
        # Must run on GUI thread — caller must ensure this or use
        # QTimer.singleShot(0, lambda: self.log_event(...)) from bg threads
        ts = datetime.now().strftime("%H:%M:%S")
        color_map = {
            "restart": ACCENT3,
            "warn":    "#FFB347",
            "error":   ACCENT2,
            "info":    TEXT_SEC,
        }
        col = color_map.get(kind, TEXT_SEC)
        # Use cursor-based insertion so auto-scroll works correctly
        cursor = self.event_log.textCursor()
        from PyQt6.QtGui import QTextCursor
        cursor.movePosition(QTextCursor.MoveOperation.End)
        self.event_log.setTextCursor(cursor)
        self.event_log.insertHtml(
            f'<span style="color:{TEXT_SEC};">[{ts}]</span>&nbsp;'
            f'<span style="color:{col};">{msg}</span><br>'
        )
        # Auto-scroll to bottom
        sb = self.event_log.verticalScrollBar()
        sb.setValue(sb.maximum())

    # ── Refresh ──────────────────────────────────────────────────────────

    def refresh(self, snap: Snapshot | None) -> None:
        if snap is None:
            return
        now = snap.ts

        def push(buf, val):
            buf.append(val)
            if len(buf) > self._maxlen:
                buf.pop(0)

        push(self._ts,        now)
        push(self._sys_cpu,   snap.sys_cpu_pct)
        push(self._sys_ram,   snap.sys_ram_used_mb)
        push(self._sys_net_s, snap.sys_net_sent_kbps)
        push(self._sys_net_r, snap.sys_net_recv_kbps)
        push(self._fx_cpu,    snap.fx_cpu_pct)
        push(self._fx_ram,    snap.fx_ram_mb)

        xs = [t - now for t in self._ts]
        self.curve_cpu.setData(xs, self._sys_cpu)
        self.curve_ram.setData(xs, self._sys_ram)
        self.curve_net_s.setData(xs, self._sys_net_s)
        self.curve_net_r.setData(xs, self._sys_net_r)
        self.curve_fx_cpu.setData(xs, self._fx_cpu)
        self.curve_fx_ram.setData(xs, self._fx_ram)

        if self._sys_ram:
            self.plot_ram.setYRange(0, max(self._sys_ram) * 1.15 + 1)
        if self._fx_ram:
            self.plot_fx_ram.setYRange(0, max(self._fx_ram) * 1.15 + 1)
        net_vals = (self._sys_net_s or [0]) + (self._sys_net_r or [0])
        self.plot_net.setYRange(0, max(net_vals) * 1.15 + 1)

        # KPI cards
        self.card_cpu.set_value(f"{snap.sys_cpu_pct:.1f}")
        self.card_ram.set_value(f"{snap.sys_ram_used_mb:.0f}")
        self.card_net_s.set_value(f"{snap.sys_net_sent_kbps:.1f}")
        self.card_net_r.set_value(f"{snap.sys_net_recv_kbps:.1f}")
        self.card_fx_cpu.set_value(f"{snap.fx_cpu_pct:.1f}")
        self.card_fx_ram.set_value(f"{snap.fx_ram_mb:.0f}")

        # Status + uptime + button state
        if snap.fx_running:
            if not self._fx_was_running:
                self._fx_start_ts = now
            self._fx_was_running = True
            self.fx_status.set_online(f"FXServer — PID {snap.fx_pid}")
            if self._fx_start_ts:
                e = int(now - self._fx_start_ts)
                h, r = divmod(e, 3600)
                m, s = divmod(r, 60)
                self.lbl_uptime.setText(f"UPTIME  {h:02d}:{m:02d}:{s:02d}")
            self.btn_start.setEnabled(False)
            self.btn_restart.setEnabled(True)
            self.btn_stop.setEnabled(True)
        else:
            self._fx_was_running = False
            self._fx_start_ts = None
            self.fx_status.set_offline("FXServer: NOT RUNNING")
            self.lbl_uptime.setText("UPTIME  —")
            self.btn_start.setEnabled(True)
            self.btn_restart.setEnabled(False)
            self.btn_stop.setEnabled(False)
