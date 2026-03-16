"""Dark industrial colour palette and Qt stylesheet for the application."""

# ── Palette ──────────────────────────────────────────────────────────────
BG_DEEP    = "#0A0C0F"   # window background
BG_PANEL   = "#111318"   # card / panel background
BG_RAISED  = "#1A1D24"   # slightly elevated surface
BG_BORDER  = "#252830"   # subtle borders

ACCENT     = "#00D4FF"   # electric cyan – primary accent
ACCENT_DIM = "#0A4A58"   # dimmed accent for fills
ACCENT2    = "#FF5F40"   # orange-red – warning / danger
ACCENT3    = "#39FF5A"   # neon green – online / healthy

TEXT_PRI   = "#E8EAED"
TEXT_SEC   = "#8A8F9E"
TEXT_DIM   = "#50545F"

CHART_CPU  = "#00D4FF"   # system cpu
CHART_RAM  = "#B45EFF"   # system ram
CHART_NET_S = "#39FF5A"  # net sent
CHART_NET_R = "#FF5F40"  # net recv
CHART_FX_CPU = "#FFD700"
CHART_FX_RAM = "#FF69B4"

# ── Stylesheet ────────────────────────────────────────────────────────────
QSS = f"""
QMainWindow, QWidget {{
    background-color: {BG_DEEP};
    color: {TEXT_PRI};
    font-family: "Consolas", "Courier New", monospace;
    font-size: 12px;
}}

/* ─ Tab Bar ─ */
QTabWidget::pane {{
    border: 1px solid {BG_BORDER};
    background: {BG_PANEL};
}}
QTabBar::tab {{
    background: {BG_RAISED};
    color: {TEXT_SEC};
    padding: 10px 22px;
    border: 1px solid {BG_BORDER};
    border-bottom: none;
    font-size: 11px;
    letter-spacing: 1.5px;
    text-transform: uppercase;
}}
QTabBar::tab:selected {{
    background: {BG_PANEL};
    color: {ACCENT};
    border-top: 2px solid {ACCENT};
}}
QTabBar::tab:hover:!selected {{
    color: {TEXT_PRI};
    background: {BG_PANEL};
}}

/* ─ Buttons ─ */
QPushButton {{
    background-color: {BG_RAISED};
    color: {TEXT_PRI};
    border: 1px solid {BG_BORDER};
    padding: 7px 18px;
    font-size: 11px;
    letter-spacing: 1px;
}}
QPushButton:hover {{
    background-color: {ACCENT_DIM};
    border-color: {ACCENT};
    color: {ACCENT};
}}
QPushButton:pressed {{
    background-color: {ACCENT};
    color: {BG_DEEP};
}}
QPushButton#danger {{
    border-color: {ACCENT2};
    color: {ACCENT2};
}}
QPushButton#danger:hover {{
    background-color: {ACCENT2};
    color: {BG_DEEP};
}}
QPushButton#success {{
    border-color: {ACCENT3};
    color: {ACCENT3};
}}
QPushButton#success:hover {{
    background-color: {ACCENT3};
    color: {BG_DEEP};
}}
QPushButton:disabled {{
    background-color: {BG_RAISED};
    color: {TEXT_DIM};
    border-color: {BG_BORDER};
}}
QPushButton#danger:disabled {{
    color: {TEXT_DIM};
    border-color: {BG_BORDER};
}}
QPushButton#success:disabled {{
    color: {TEXT_DIM};
    border-color: {BG_BORDER};
}}

/* ─ Line Edits ─ */
QLineEdit, QSpinBox, QComboBox {{
    background: {BG_RAISED};
    border: 1px solid {BG_BORDER};
    color: {TEXT_PRI};
    padding: 5px 8px;
    selection-background-color: {ACCENT_DIM};
}}
QLineEdit:focus, QSpinBox:focus, QComboBox:focus {{
    border-color: {ACCENT};
}}
QComboBox::drop-down {{
    border: none;
    padding-right: 8px;
}}
QComboBox QAbstractItemView {{
    background: {BG_RAISED};
    border: 1px solid {BG_BORDER};
    selection-background-color: {ACCENT_DIM};
    color: {TEXT_PRI};
}}

/* ─ Labels ─ */
QLabel#sectionTitle {{
    color: {ACCENT};
    font-size: 10px;
    letter-spacing: 2px;
    text-transform: uppercase;
    font-weight: bold;
}}
QLabel#statValue {{
    color: {TEXT_PRI};
    font-size: 20px;
    font-weight: bold;
}}
QLabel#statUnit {{
    color: {TEXT_SEC};
    font-size: 11px;
}}
QLabel#statusOnline {{
    color: {ACCENT3};
    font-weight: bold;
}}
QLabel#statusOffline {{
    color: {ACCENT2};
    font-weight: bold;
}}
QLabel#updateBadge {{
    background-color: #FF3300;
    color: #FFFFFF;
    font-size: 11px;
    font-weight: bold;
    padding: 4px 12px;
    letter-spacing: 1.5px;
    border: 1px solid #FF6644;
    border-radius: 2px;
}}
QLabel#updateBadgePulse {{
    background-color: #FF6600;
    color: #FFFFFF;
    font-size: 11px;
    font-weight: bold;
    padding: 4px 12px;
    letter-spacing: 1.5px;
    border: 1px solid #FFAA44;
    border-radius: 2px;
}}

/* ─ Scroll bars ─ */
QScrollBar:vertical {{
    background: {BG_PANEL};
    width: 6px;
}}
QScrollBar::handle:vertical {{
    background: {BG_BORDER};
    min-height: 20px;
}}
QScrollBar::handle:vertical:hover {{
    background: {ACCENT};
}}
QScrollBar::add-line:vertical, QScrollBar::sub-line:vertical {{
    height: 0;
}}

/* ─ Group boxes ─ */
QGroupBox {{
    border: 1px solid {BG_BORDER};
    margin-top: 14px;
    padding-top: 8px;
    color: {TEXT_SEC};
    font-size: 10px;
    letter-spacing: 1.5px;
    text-transform: uppercase;
}}
QGroupBox::title {{
    subcontrol-origin: margin;
    subcontrol-position: top left;
    padding: 0 6px;
    color: {TEXT_SEC};
}}

/* ─ Check boxes ─ */
QCheckBox {{
    color: {TEXT_PRI};
    spacing: 8px;
}}
QCheckBox::indicator {{
    width: 14px; height: 14px;
    border: 1px solid {BG_BORDER};
    background: {BG_RAISED};
}}
QCheckBox::indicator:checked {{
    background: {ACCENT};
    border-color: {ACCENT};
}}

/* ─ Tooltips ─ */
QToolTip {{
    background: {BG_RAISED};
    border: 1px solid {ACCENT};
    color: {TEXT_PRI};
    padding: 4px 8px;
}}

/* ─ Update badge ─ */
QLabel#updateBadge {{
    background: {ACCENT2};
    color: #FFFFFF;
    font-size: 11px;
    font-weight: bold;
    padding: 4px 12px;
    letter-spacing: 1px;
    border: 1px solid #FF8C6A;
}}

/* ─ Splitter ─ */
QSplitter::handle {{
    background: {BG_BORDER};
}}
"""
