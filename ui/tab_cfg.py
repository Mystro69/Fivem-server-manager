"""CFG editor tab — parse, display, and edit FiveM .cfg files."""
from __future__ import annotations
import os
from PyQt6.QtWidgets import (
    QWidget, QVBoxLayout, QHBoxLayout, QLabel, QPushButton,
    QTabWidget, QTableWidget, QTableWidgetItem, QHeaderView,
    QFileDialog, QMessageBox, QAbstractItemView, QDialog,
    QFormLayout, QLineEdit, QComboBox, QDialogButtonBox,
)
from PyQt6.QtCore import Qt
from PyQt6.QtGui import QColor

from core.cfg_parser import parse_cfg, write_cfg, CfgEntry, _SINGLE_ARG, _KEY_VALUE
from ui.theme import ACCENT, ACCENT2, ACCENT3, TEXT_PRI, TEXT_SEC, BG_PANEL, BG_RAISED, BG_BORDER


# ── Add-row dialog ────────────────────────────────────────────────────────

class _AddRowDialog(QDialog):
    """Small dialog to compose a new cfg line."""

    COMMON = [
        "ensure", "start", "stop", "exec",
        "set", "setr", "sets",
        "add_principal", "remove_principal",
        "add_ace", "remove_ace",
        "sv_maxclients", "sv_hostname", "sv_licenseKey",
        "sv_scriptHookAllowed", "sv_enforceGameBuild",
        "load_server_icon",
    ]

    def __init__(self, parent=None):
        super().__init__(parent)
        self.setWindowTitle("Add New Line")
        self.setMinimumWidth(420)
        self.setStyleSheet(
            f"QDialog{{background:{BG_PANEL};color:{TEXT_PRI};}}"
            f"QLabel{{color:{TEXT_SEC};}}"
        )
        layout = QFormLayout(self)
        layout.setSpacing(10)

        self.cmb_directive = QComboBox()
        self.cmb_directive.setEditable(True)
        self.cmb_directive.addItems(self.COMMON)
        self.cmb_directive.currentTextChanged.connect(self._on_directive_change)
        layout.addRow("Directive:", self.cmb_directive)

        self.le_key = QLineEdit()
        self.le_key.setPlaceholderText("Variable name (only for set/setr/sets)")
        layout.addRow("Key:", self.le_key)

        self.le_value = QLineEdit()
        self.le_value.setPlaceholderText("Value / argument")
        layout.addRow("Value:", self.le_value)

        self.le_comment = QLineEdit()
        self.le_comment.setPlaceholderText("Optional inline comment")
        layout.addRow("Comment:", self.le_comment)

        btns = QDialogButtonBox(QDialogButtonBox.StandardButton.Ok |
                                QDialogButtonBox.StandardButton.Cancel)
        btns.accepted.connect(self.accept)
        btns.rejected.connect(self.reject)
        layout.addRow(btns)
        self._on_directive_change(self.cmb_directive.currentText())

    def _on_directive_change(self, text: str) -> None:
        needs_key = text in _KEY_VALUE
        self.le_key.setEnabled(needs_key)
        self.le_key.setPlaceholderText(
            "Variable name" if needs_key else "— not used for this directive —"
        )

    def result_entry(self) -> CfgEntry:
        return CfgEntry(
            line_no=0,
            directive=self.cmb_directive.currentText().strip(),
            key=self.le_key.text().strip(),
            value=self.le_value.text().strip(),
            comment=self.le_comment.text().strip(),
        )


# ── Main tab ─────────────────────────────────────────────────────────────

class CfgTab(QWidget):
    def __init__(self, cfg: dict, parent=None):
        super().__init__(parent)
        self.cfg = cfg
        self._open_files: dict[str, list[CfgEntry]] = {}
        self._build_ui()
        default = self.cfg["server"].get("server_cfg_path", "")
        if default:
            self._load_file(default)

    # ── UI ────────────────────────────────────────────────────────────────

    def _build_ui(self) -> None:
        root = QVBoxLayout(self)
        root.setContentsMargins(16, 14, 16, 14)
        root.setSpacing(10)

        hdr = QHBoxLayout()
        title = QLabel("CFG EDITOR")
        title.setStyleSheet(f"color:{ACCENT};font-size:14px;font-weight:bold;letter-spacing:3px;")
        hdr.addWidget(title)
        hdr.addStretch()

        for label, width, name, slot in [
            ("＋  Open .cfg",  130, "",       self._browse_open),
            ("✚  Add Line",    110, "",       self._add_row),
            ("🗑  Delete Row", 120, "danger", self._delete_rows),
            ("💾  Save",       100, "",       self._save_current),
            ("↺  Reload",      100, "",       self._reload_current),
        ]:
            btn = QPushButton(label)
            btn.setFixedWidth(width)
            if name:
                btn.setObjectName(name)
            btn.clicked.connect(slot)
            hdr.addWidget(btn)
            if label == "✚  Add Line":
                self._btn_add = btn
            elif "Delete" in label:
                self._btn_del = btn

        root.addLayout(hdr)

        self.lbl_info = QLabel("")
        self.lbl_info.setStyleSheet(f"color:{TEXT_SEC};font-size:10px;")
        root.addWidget(self.lbl_info)

        self.file_tabs = QTabWidget()
        self.file_tabs.setTabsClosable(True)
        self.file_tabs.tabCloseRequested.connect(self._close_tab)
        root.addWidget(self.file_tabs)

    # ── Start directory ───────────────────────────────────────────────────

    def _start_dir(self) -> str:
        cfg_path = self.cfg["server"].get("server_cfg_path", "")
        if cfg_path:
            d = os.path.dirname(cfg_path)
            if os.path.isdir(d):
                return d
        fx_path = self.cfg["server"].get("fxserver_path", "")
        if fx_path and os.path.isdir(fx_path):
            return fx_path
        return os.path.expanduser("~")

    def _browse_open(self) -> None:
        path, _ = QFileDialog.getOpenFileName(
            self, "Open .cfg file", self._start_dir(),
            "Config files (*.cfg);;All files (*)"
        )
        if path:
            self._load_file(path)

    # ── Load ──────────────────────────────────────────────────────────────

    def _load_file(self, path: str) -> None:
        for i in range(self.file_tabs.count()):
            if self.file_tabs.tabToolTip(i) == path:
                self.file_tabs.setCurrentIndex(i)
                return
        entries = parse_cfg(path)
        if not entries:
            self._info(f"⚠ Could not parse or file is empty: {path}", ACCENT2)
            return
        self._open_files[path] = entries
        tbl = self._make_table(entries, path)
        name = os.path.basename(path)
        idx = self.file_tabs.addTab(tbl, name)
        self.file_tabs.setTabToolTip(idx, path)
        self.file_tabs.setCurrentIndex(idx)
        self._info(f"Loaded {len(entries)} entries  ·  {path}", ACCENT3)

    # ── Table builder ─────────────────────────────────────────────────────

    _TABLE_STYLE = (
        f"QTableWidget{{background:{BG_PANEL};border:1px solid {BG_BORDER};"
        f"color:{TEXT_PRI};gridline-color:{BG_BORDER};"
        f"alternate-background-color:{BG_RAISED};}}"
        f"QTableWidget::item:selected{{background:{ACCENT}33;color:{TEXT_PRI};}}"
        f"QHeaderView::section{{background:{BG_RAISED};color:{TEXT_SEC};"
        f"border:1px solid {BG_BORDER};padding:4px;font-size:10px;letter-spacing:1px;}}"
    )

    def _make_table(self, entries: list[CfgEntry], path: str) -> QTableWidget:
        tbl = QTableWidget(len(entries), 4)
        tbl.setHorizontalHeaderLabels(["Line", "Directive", "Key / Variable", "Value"])
        tbl.verticalHeader().setVisible(False)
        tbl.setSelectionBehavior(QAbstractItemView.SelectionBehavior.SelectRows)
        tbl.setSelectionMode(QAbstractItemView.SelectionMode.ExtendedSelection)
        tbl.setStyleSheet(self._TABLE_STYLE)
        tbl.setAlternatingRowColors(True)
        h = tbl.horizontalHeader()
        h.setSectionResizeMode(0, QHeaderView.ResizeMode.Fixed)
        h.setSectionResizeMode(1, QHeaderView.ResizeMode.Fixed)
        h.setSectionResizeMode(2, QHeaderView.ResizeMode.ResizeToContents)
        h.setSectionResizeMode(3, QHeaderView.ResizeMode.Stretch)
        tbl.setColumnWidth(0, 50)
        tbl.setColumnWidth(1, 130)

        tbl.blockSignals(True)
        self._populate_rows(tbl, entries)
        tbl.blockSignals(False)

        def _changed(r, c):
            elist = self._open_files.get(path, [])
            if 0 <= r < len(elist):
                item = tbl.item(r, c)
                if not item:
                    return
                if c == 2:   # key
                    elist[r].key = item.text()
                elif c == 3:  # value
                    elist[r].value = item.text()

        tbl.cellChanged.connect(_changed)
        return tbl

    def _populate_rows(self, tbl: QTableWidget, entries: list[CfgEntry]) -> None:
        """Fill rows from entries list (call with signals blocked)."""
        tbl.setRowCount(len(entries))
        _ro = ~Qt.ItemFlag.ItemIsEditable
        for row, e in enumerate(entries):
            # Line number – read-only
            line_item = QTableWidgetItem(str(e.line_no) if e.line_no else "new")
            line_item.setFlags(line_item.flags() & _ro)
            line_item.setForeground(QColor(TEXT_SEC))
            tbl.setItem(row, 0, line_item)

            # Directive – read-only (use Add Row dialog to change)
            dir_item = QTableWidgetItem(e.directive)
            dir_item.setFlags(dir_item.flags() & _ro)
            dir_item.setForeground(QColor(ACCENT))
            tbl.setItem(row, 1, dir_item)

            # Key – editable (blank for single-arg directives)
            key_item = QTableWidgetItem(e.key)
            key_item.setForeground(QColor(TEXT_SEC))
            tbl.setItem(row, 2, key_item)

            # Value – editable
            tbl.setItem(row, 3, QTableWidgetItem(e.value))

    # ── Add row ───────────────────────────────────────────────────────────

    def _add_row(self) -> None:
        idx = self.file_tabs.currentIndex()
        if idx < 0:
            self._info("Open a .cfg file first.", ACCENT2)
            return
        path = self.file_tabs.tabToolTip(idx)
        tbl: QTableWidget = self.file_tabs.currentWidget()
        entries = self._open_files.get(path)
        if tbl is None or entries is None:
            return

        dlg = _AddRowDialog(self)
        if dlg.exec() != QDialog.DialogCode.Accepted:
            return

        entry = dlg.result_entry()
        if not entry.directive:
            self._info("Directive cannot be empty.", ACCENT2)
            return

        entries.append(entry)
        tbl.blockSignals(True)
        tbl.insertRow(tbl.rowCount())
        row = tbl.rowCount() - 1
        self._populate_rows(tbl, entries)
        tbl.blockSignals(False)
        tbl.scrollToBottom()
        self._info(f"Added new row. Click Save to write to disk.", ACCENT3)

    # ── Delete rows ───────────────────────────────────────────────────────

    def _delete_rows(self) -> None:
        idx = self.file_tabs.currentIndex()
        if idx < 0:
            return
        path = self.file_tabs.tabToolTip(idx)
        tbl: QTableWidget = self.file_tabs.currentWidget()
        entries = self._open_files.get(path)
        if tbl is None or entries is None:
            return

        rows = sorted({i.row() for i in tbl.selectedItems()}, reverse=True)
        if not rows:
            self._info("Select one or more rows first.", ACCENT2)
            return

        if QMessageBox.question(
            self, "Delete rows",
            f"Delete {len(rows)} row(s)?\n(Write to disk only when you click Save.)",
            QMessageBox.StandardButton.Yes | QMessageBox.StandardButton.No,
        ) != QMessageBox.StandardButton.Yes:
            return

        tbl.blockSignals(True)
        for r in rows:
            if 0 <= r < len(entries):
                entries.pop(r)
            tbl.removeRow(r)
        tbl.blockSignals(False)
        self._info(f"Deleted {len(rows)} row(s). Click Save to apply.", ACCENT3)

    # ── Save / Reload / Close ─────────────────────────────────────────────

    def _save_current(self) -> None:
        idx = self.file_tabs.currentIndex()
        if idx < 0:
            return
        path = self.file_tabs.tabToolTip(idx)
        entries = self._open_files.get(path)
        if entries is None:
            return
        try:
            write_cfg(path, entries)
            self._info(f"✅  Saved → {path}", ACCENT3)
        except Exception as exc:
            self._info(f"❌  Save failed: {exc}", ACCENT2)

    def _reload_current(self) -> None:
        idx = self.file_tabs.currentIndex()
        if idx < 0:
            return
        path = self.file_tabs.tabToolTip(idx)
        entries = parse_cfg(path)
        if not entries:
            self._info(f"⚠ Reload failed: {path}", ACCENT2)
            return
        self._open_files[path] = entries
        new_tbl = self._make_table(entries, path)
        name = self.file_tabs.tabText(idx)
        self.file_tabs.removeTab(idx)
        self.file_tabs.insertTab(idx, new_tbl, name)
        self.file_tabs.setTabToolTip(idx, path)
        self.file_tabs.setCurrentIndex(idx)
        self._info(f"↺  Reloaded {len(entries)} entries", ACCENT3)

    def _close_tab(self, idx: int) -> None:
        self._open_files.pop(self.file_tabs.tabToolTip(idx), None)
        self.file_tabs.removeTab(idx)

    def _info(self, msg: str, color: str = TEXT_SEC) -> None:
        self.lbl_info.setText(msg)
        self.lbl_info.setStyleSheet(f"color:{color};font-size:10px;")
