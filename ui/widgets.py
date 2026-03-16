"""Shared reusable UI components."""
from __future__ import annotations
from PyQt6.QtWidgets import QWidget, QVBoxLayout, QHBoxLayout, QLabel, QFrame
from PyQt6.QtCore import Qt
from ui.theme import (BG_PANEL, BG_RAISED, BG_BORDER,
                      ACCENT, TEXT_PRI, TEXT_SEC, ACCENT3, ACCENT2)


class StatCard(QWidget):
    """A small KPI card: icon + title + big value + unit."""

    def __init__(self, title: str, unit: str = "", color: str = ACCENT, parent=None):
        super().__init__(parent)
        self.color = color
        self._setup_ui(title, unit)

    def _setup_ui(self, title: str, unit: str) -> None:
        self.setMinimumWidth(140)
        layout = QVBoxLayout(self)
        layout.setContentsMargins(14, 12, 14, 12)
        layout.setSpacing(4)

        # Accent bar
        bar = QFrame()
        bar.setFixedHeight(2)
        bar.setStyleSheet(f"background: {self.color}; border: none;")
        layout.addWidget(bar)

        # Title
        lbl_title = QLabel(title.upper())
        lbl_title.setObjectName("sectionTitle")
        lbl_title.setStyleSheet(f"color: {self.color}; font-size: 9px; letter-spacing: 2px;")
        layout.addWidget(lbl_title)

        # Value row
        val_row = QHBoxLayout()
        val_row.setSpacing(4)
        self._val_label = QLabel("—")
        self._val_label.setObjectName("statValue")
        self._val_label.setStyleSheet(
            f"color: {TEXT_PRI}; font-size: 22px; font-weight: bold;"
        )
        val_row.addWidget(self._val_label)

        self._unit_label = QLabel(unit)
        self._unit_label.setObjectName("statUnit")
        self._unit_label.setAlignment(Qt.AlignmentFlag.AlignBottom)
        val_row.addWidget(self._unit_label)
        val_row.addStretch()
        layout.addLayout(val_row)

        self.setStyleSheet(
            f"StatCard {{ background: {BG_PANEL}; border: 1px solid {BG_BORDER}; }}"
        )

    def set_value(self, val: str) -> None:
        self._val_label.setText(val)

    def set_color(self, color: str) -> None:
        self._val_label.setStyleSheet(
            f"color: {color}; font-size: 22px; font-weight: bold;"
        )


class SectionLabel(QLabel):
    def __init__(self, text: str, parent=None):
        super().__init__(text.upper(), parent)
        self.setObjectName("sectionTitle")
        self.setStyleSheet(
            f"color: {ACCENT}; font-size: 10px; letter-spacing: 2px;"
            f" margin-top: 10px; margin-bottom: 4px;"
        )


class Divider(QFrame):
    def __init__(self, parent=None):
        super().__init__(parent)
        self.setFrameShape(QFrame.Shape.HLine)
        self.setStyleSheet(f"color: {BG_BORDER};")


class StatusDot(QLabel):
    """A coloured ● indicator + text."""

    def __init__(self, parent=None):
        super().__init__(parent)
        self.set_offline()

    def set_online(self, text: str = "ONLINE") -> None:
        self.setText(f"● {text}")
        self.setStyleSheet(f"color: {ACCENT3}; font-weight: bold; font-size: 11px;")

    def set_offline(self, text: str = "OFFLINE") -> None:
        self.setText(f"● {text}")
        self.setStyleSheet(f"color: {ACCENT2}; font-weight: bold; font-size: 11px;")

    def set_unknown(self, text: str = "UNKNOWN") -> None:
        self.setText(f"● {text}")
        self.setStyleSheet(f"color: {TEXT_SEC}; font-weight: bold; font-size: 11px;")
