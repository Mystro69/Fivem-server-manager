"""Resource explorer tab — browse and manage the FiveM resources directory."""
from __future__ import annotations
import os
import shutil
import subprocess
from PyQt6.QtWidgets import (
    QWidget, QVBoxLayout, QHBoxLayout, QLabel, QPushButton,
    QTreeWidget, QTreeWidgetItem, QMenu, QInputDialog,
    QMessageBox, QSplitter, QTextEdit, QFileDialog,
)
from PyQt6.QtCore import Qt, QThread, pyqtSignal
from PyQt6.QtGui import QColor

from ui.theme import ACCENT, ACCENT2, ACCENT3, TEXT_PRI, TEXT_SEC, BG_PANEL, BG_RAISED, BG_BORDER
from ui.widgets import SectionLabel

_DUMMY = "__dummy__"   # sentinel child for lazy-expand


class _ScanThread(QThread):
    done = pyqtSignal(list)

    def __init__(self, root: str):
        super().__init__()
        self._root = root

    def run(self):
        items = []
        try:
            for e in sorted(os.scandir(self._root),
                            key=lambda x: (not x.is_dir(), x.name.lower())):
                try:
                    if e.is_dir():
                        n = sum(1 for _ in os.scandir(e.path))
                        items.append((e.name, e.path, True, n))
                    else:
                        items.append((e.name, e.path, False, e.stat().st_size // 1024))
                except Exception:
                    pass
        except Exception:
            pass
        self.done.emit(items)


class ResourcesTab(QWidget):
    def __init__(self, cfg: dict, parent=None):
        super().__init__(parent)
        self.cfg = cfg
        self._current_root = ""
        self._scan_thread: _ScanThread | None = None
        self._build_ui()
        self._try_auto_load()

    # ── UI ──────────────────────────────────────────────────────────────

    def _build_ui(self) -> None:
        root_layout = QVBoxLayout(self)
        root_layout.setContentsMargins(16, 14, 16, 14)
        root_layout.setSpacing(10)

        hdr = QHBoxLayout()
        title = QLabel("RESOURCE EXPLORER")
        title.setStyleSheet(f"color:{ACCENT};font-size:14px;font-weight:bold;letter-spacing:3px;")
        hdr.addWidget(title)
        hdr.addStretch()

        self.btn_pick = QPushButton("📁  Set Folder")
        self.btn_pick.clicked.connect(self._browse_root)
        hdr.addWidget(self.btn_pick)

        self.btn_open_root = QPushButton("⬡  Open Root in Explorer")
        self.btn_open_root.clicked.connect(self._open_root_in_explorer)
        hdr.addWidget(self.btn_open_root)

        self.btn_refresh = QPushButton("↺  Refresh")
        self.btn_refresh.setFixedWidth(90)
        self.btn_refresh.clicked.connect(self._refresh)
        hdr.addWidget(self.btn_refresh)
        root_layout.addLayout(hdr)

        path_row = QHBoxLayout()
        self.lbl_path = QLabel("No folder selected")
        self.lbl_path.setStyleSheet(f"color:{TEXT_SEC};font-size:10px;")
        path_row.addWidget(self.lbl_path)
        path_row.addStretch()
        self.lbl_count = QLabel("")
        self.lbl_count.setStyleSheet(f"color:{TEXT_SEC};font-size:10px;")
        path_row.addWidget(self.lbl_count)
        root_layout.addLayout(path_row)

        splitter = QSplitter(Qt.Orientation.Horizontal)

        # Tree
        self.tree = QTreeWidget()
        self.tree.setHeaderLabels(["Name", "Type", "Items / Size"])
        self.tree.setColumnWidth(0, 260)
        self.tree.setColumnWidth(1, 70)
        self.tree.setAnimated(True)
        self.tree.setStyleSheet(
            f"QTreeWidget {{background:{BG_PANEL};border:1px solid {BG_BORDER};color:{TEXT_PRI};}}"
            f"QTreeWidget::item:selected {{background:{ACCENT}33;}}"
            f"QTreeWidget::item:hover {{background:{BG_RAISED};}}"
            f"QHeaderView::section {{background:{BG_RAISED};color:{TEXT_SEC};"
            f"border:1px solid {BG_BORDER};padding:4px;font-size:10px;letter-spacing:1px;}}"
        )
        self.tree.setContextMenuPolicy(Qt.ContextMenuPolicy.CustomContextMenu)
        self.tree.customContextMenuRequested.connect(self._context_menu)
        # Lazy expand on arrow click / expand
        self.tree.itemExpanded.connect(self._on_item_expanded)
        # Single click shows details; double click drills in
        self.tree.itemClicked.connect(self._on_item_clicked)
        splitter.addWidget(self.tree)

        # Detail panel
        detail_w = QWidget()
        detail_w.setStyleSheet(f"background:{BG_PANEL};border:1px solid {BG_BORDER};")
        dl = QVBoxLayout(detail_w)
        dl.setContentsMargins(10, 10, 10, 10)
        self.lbl_detail_title = QLabel("SELECT A RESOURCE")
        self.lbl_detail_title.setStyleSheet(
            f"color:{ACCENT};font-size:10px;font-weight:bold;letter-spacing:2px;"
        )
        dl.addWidget(self.lbl_detail_title)
        self.detail_text = QTextEdit()
        self.detail_text.setReadOnly(True)
        self.detail_text.setStyleSheet(
            f"background:{BG_RAISED};border:none;color:{TEXT_SEC};font-size:11px;"
        )
        dl.addWidget(self.detail_text)
        self.btn_open_sel = QPushButton("📂  Open Selected in Explorer")
        self.btn_open_sel.clicked.connect(self._open_selected_in_explorer)
        dl.addWidget(self.btn_open_sel)
        splitter.addWidget(detail_w)
        splitter.setSizes([620, 280])
        root_layout.addWidget(splitter)

    # ── Auto-detect ──────────────────────────────────────────────────────

    def _try_auto_load(self) -> None:
        fx = self.cfg["server"].get("fxserver_path", "")
        for candidate in [
            os.path.join(os.path.dirname(fx), "server-data", "resources"),
            os.path.join(os.path.dirname(fx), "resources"),
            os.path.join(fx, "resources"),
        ]:
            if os.path.isdir(candidate):
                self._load_root(candidate)
                return

    def _browse_root(self) -> None:
        start = self._current_root or self.cfg["server"].get("fxserver_path", "") or os.path.expanduser("~")
        path = QFileDialog.getExistingDirectory(self, "Select resources folder", start)
        if path:
            self._load_root(path)

    def _load_root(self, path: str) -> None:
        self._current_root = path
        self.lbl_path.setText(path)
        self._refresh()

    def _refresh(self) -> None:
        if not self._current_root:
            return
        self.tree.clear()
        self.btn_refresh.setEnabled(False)
        self._scan_thread = _ScanThread(self._current_root)
        self._scan_thread.done.connect(self._on_scan_done)
        self._scan_thread.start()

    def _on_scan_done(self, items: list) -> None:
        self.btn_refresh.setEnabled(True)
        self.tree.clear()
        dirs  = [i for i in items if i[2]]
        files = [i for i in items if not i[2]]
        self.lbl_count.setText(f"{len(dirs)} resources  •  {len(files)} files")

        for name, path, is_dir, extra in items:
            node = QTreeWidgetItem(self.tree)
            node.setText(0, name)
            node.setData(0, Qt.ItemDataRole.UserRole, path)
            if is_dir:
                node.setText(1, "resource")
                node.setText(2, f"{extra} items")
                node.setForeground(0, QColor(ACCENT))
                node.setForeground(1, QColor(TEXT_SEC))
                # Add dummy child so the expand arrow appears
                if extra > 0:
                    dummy = QTreeWidgetItem(node)
                    dummy.setText(0, _DUMMY)
            else:
                node.setText(1, name.rsplit(".", 1)[-1] if "." in name else "file")
                node.setText(2, f"{extra} KB")

    # ── Lazy expand ──────────────────────────────────────────────────────

    def _on_item_expanded(self, item: QTreeWidgetItem) -> None:
        """Replace dummy child with real children on first expand."""
        if item.childCount() == 1 and item.child(0).text(0) == _DUMMY:
            item.takeChildren()
            path = item.data(0, Qt.ItemDataRole.UserRole)
            self._populate_children(item, path)

    def _populate_children(self, parent: QTreeWidgetItem, folder: str) -> None:
        try:
            entries = sorted(os.scandir(folder),
                             key=lambda e: (not e.is_dir(), e.name.lower()))
        except Exception:
            return
        for e in entries:
            child = QTreeWidgetItem(parent)
            child.setText(0, e.name)
            child.setData(0, Qt.ItemDataRole.UserRole, e.path)
            try:
                if e.is_dir():
                    n = sum(1 for _ in os.scandir(e.path))
                    child.setText(1, "dir")
                    child.setText(2, f"{n} items")
                    child.setForeground(0, QColor(TEXT_SEC))
                    if n > 0:
                        dummy = QTreeWidgetItem(child)
                        dummy.setText(0, _DUMMY)
                else:
                    sz = e.stat().st_size // 1024
                    ext = e.name.rsplit(".", 1)[-1] if "." in e.name else "file"
                    child.setText(1, ext)
                    child.setText(2, f"{sz} KB")
            except Exception:
                pass

    # ── Click handlers ───────────────────────────────────────────────────

    def _on_item_clicked(self, item: QTreeWidgetItem, col: int) -> None:
        path = item.data(0, Qt.ItemDataRole.UserRole)
        if not path:
            return
        if os.path.isdir(path):
            self._show_dir_detail(path)
        else:
            self._show_file_detail(path)

    def _show_dir_detail(self, path: str) -> None:
        self.lbl_detail_title.setText(os.path.basename(path).upper())
        try:
            entries = list(os.scandir(path))
            total = sum(e.stat().st_size for e in entries if e.is_file())
            lines = [
                f"Path:  {path}",
                f"Items: {len(entries)}   Total: {total // 1024} KB",
                "─" * 38,
            ]
            for e in sorted(entries, key=lambda x: (not x.is_dir(), x.name.lower())):
                try:
                    prefix = "[DIR]" if e.is_dir() else "     "
                    sz = "" if e.is_dir() else f"  {e.stat().st_size // 1024} KB"
                    lines.append(f"  {prefix}  {e.name}{sz}")
                except Exception:
                    lines.append(f"  {e.name}")
        except Exception as exc:
            lines = [str(exc)]
        self.detail_text.setText("\n".join(lines))

    def _show_file_detail(self, path: str) -> None:
        name = os.path.basename(path)
        self.lbl_detail_title.setText(name.upper())
        ext = name.rsplit(".", 1)[-1].lower() if "." in name else ""
        if ext in ("lua", "js", "json", "cfg", "txt", "md", "yml", "yaml", "xml", "sql"):
            try:
                content = open(path, encoding="utf-8", errors="replace").read(8000)
                self.detail_text.setText(content)
            except Exception as exc:
                self.detail_text.setText(str(exc))
        else:
            sz = os.path.getsize(path) // 1024
            self.detail_text.setText(f"Binary / non-text file\nPath: {path}\nSize: {sz} KB")

    # ── Context menu ─────────────────────────────────────────────────────

    def _context_menu(self, pos) -> None:
        item = self.tree.itemAt(pos)
        if not item:
            return
        path = item.data(0, Qt.ItemDataRole.UserRole)
        if not path:
            return
        menu = QMenu(self)
        menu.setStyleSheet(
            f"QMenu {{background:{BG_RAISED};border:1px solid {BG_BORDER};color:{TEXT_PRI};}}"
            f"QMenu::item:selected {{background:{ACCENT}33;}}"
        )
        act_open   = menu.addAction("📂  Open in Explorer")
        act_rename = menu.addAction("✎   Rename")
        menu.addSeparator()
        act_delete = menu.addAction("🗑  Delete")
        action = menu.exec(self.tree.viewport().mapToGlobal(pos))
        if action == act_open:
            self._open_path_in_explorer(path)
        elif action == act_rename:
            self._rename_item(item, path)
        elif action == act_delete:
            self._delete_item(item, path)

    # ── Explorer helpers — FIXED ─────────────────────────────────────────

    def _open_root_in_explorer(self) -> None:
        if self._current_root and os.path.isdir(self._current_root):
            self._open_path_in_explorer(self._current_root)

    def _open_selected_in_explorer(self) -> None:
        item = self.tree.currentItem()
        if not item:
            return
        path = item.data(0, Qt.ItemDataRole.UserRole)
        if path:
            self._open_path_in_explorer(path)

    def _open_path_in_explorer(self, path: str) -> None:
        """
        Open path in Windows Explorer.
        - If path is a FILE  → open its parent folder and select the file.
        - If path is a DIR   → open the folder directly.
        Uses the /select flag on Windows so the item is highlighted.
        """
        if not path or not os.path.exists(path):
            QMessageBox.warning(self, "Not found", f"Path does not exist:\n{path}")
            return
        try:
            if os.name == "nt":
                if os.path.isfile(path):
                    # /select highlights the specific file
                    subprocess.Popen(["explorer", "/select,", os.path.normpath(path)])
                else:
                    subprocess.Popen(["explorer", os.path.normpath(path)])
            else:
                # Linux / macOS fallback
                target = path if os.path.isdir(path) else os.path.dirname(path)
                subprocess.Popen(["xdg-open", target])
        except Exception as exc:
            QMessageBox.warning(self, "Error opening Explorer", str(exc))

    # ── Rename / Delete ──────────────────────────────────────────────────

    def _rename_item(self, item: QTreeWidgetItem, path: str) -> None:
        old_name = os.path.basename(path)
        new_name, ok = QInputDialog.getText(self, "Rename", "New name:", text=old_name)
        if not ok or not new_name or new_name == old_name:
            return
        new_path = os.path.join(os.path.dirname(path), new_name)
        try:
            os.rename(path, new_path)
            item.setText(0, new_name)
            item.setData(0, Qt.ItemDataRole.UserRole, new_path)
        except Exception as exc:
            QMessageBox.critical(self, "Rename failed", str(exc))

    def _delete_item(self, item: QTreeWidgetItem, path: str) -> None:
        name = os.path.basename(path)
        reply = QMessageBox.question(
            self, "Confirm Delete",
            f"Permanently delete '{name}'?\nThis cannot be undone.",
            QMessageBox.StandardButton.Yes | QMessageBox.StandardButton.No,
        )
        if reply != QMessageBox.StandardButton.Yes:
            return
        try:
            shutil.rmtree(path) if os.path.isdir(path) else os.remove(path)
            p = item.parent()
            if p:
                p.removeChild(item)
            else:
                self.tree.takeTopLevelItem(self.tree.indexOfTopLevelItem(item))
        except Exception as exc:
            QMessageBox.critical(self, "Delete failed", str(exc))
