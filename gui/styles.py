"""Pastel colour scheme and the Qt style sheet for the whole app."""

COLORS = {
    "BG": "#FBF8FF",        # page background (very light lavender)
    "CARD": "#FFFFFF",
    "BORDER": "#EBE4F7",
    "TEXT": "#3B3355",      # soft plum, easy to read on pastel colours
    "MUTED": "#8A819E",
    "SIDEBAR": "#EFE8FB",
    "LAV": "#CDB9F7",       # lavender
    "LAVD": "#B9A2F0",
    "PINK": "#F9D5EC",
    "PINKD": "#F5C2E0",
    "MINT": "#CFF1E3",
    "MINTD": "#B9E8D5",
    "PEACH": "#FFE3D1",
}

_TEMPLATE = """
QWidget { color: @TEXT; font-family: 'Segoe UI'; font-size: 10pt; }
QWidget#root { background: @BG; }
QFrame#sidebar { background: @SIDEBAR; border-radius: 24px; }
QFrame#card { background: @CARD; border: 1px solid @BORDER; border-radius: 20px; }

QLabel#title { font-size: 13pt; font-weight: 700; }
QLabel#muted { color: @MUTED; }
QLabel#name { font-size: 22pt; font-weight: 700; }
QLabel#status { color: @MUTED; font-size: 11pt; }

QPushButton { border: none; border-radius: 12px; padding: 9px 14px; background: @PINK; font-weight: 600; }
QPushButton:hover { background: @PINKD; }
QPushButton:disabled { background: #F2EEF8; color: #B9B1CC; }
QPushButton#nav { background: transparent; border-radius: 16px; font-size: 17pt; padding: 10px; }
QPushButton#nav:hover { background: #E4DAF8; }
QPushButton#nav:checked { background: @LAV; }
QPushButton#primary { background: @LAV; padding: 10px 22px; border-radius: 20px; }
QPushButton#primary:hover { background: @LAVD; }
QPushButton#mic { background: @MINT; border-radius: 22px; min-width: 44px; max-width: 44px; min-height: 44px; max-height: 44px; padding: 0; font-size: 14pt; }
QPushButton#mic:hover { background: @MINTD; }
QPushButton#action { background: @PEACH; padding: 10px 8px; }
QPushButton#action:hover { background: #FFD3B8; }

QLineEdit { background: #FFFFFF; border: 1px solid @BORDER; border-radius: 20px; padding: 10px 16px; selection-background-color: @LAV; }
QLineEdit:focus { border: 1px solid @LAV; }

QProgressBar { background: #F1ECFA; border: none; border-radius: 6px; min-height: 12px; max-height: 12px; }
QProgressBar::chunk { background: @LAV; border-radius: 6px; }

QScrollArea { border: none; background: transparent; }
QScrollBar:vertical { width: 8px; background: transparent; margin: 0; }
QScrollBar::handle:vertical { background: #DCD0F3; border-radius: 4px; min-height: 30px; }
QScrollBar::add-line:vertical, QScrollBar::sub-line:vertical { height: 0; }
QTextBrowser { background: transparent; border: none; }

QCheckBox { spacing: 10px; }
QCheckBox::indicator { width: 20px; height: 20px; border-radius: 6px; border: 2px solid @LAV; background: white; }
QCheckBox::indicator:checked { background: @LAV; }
"""

STYLE = _TEMPLATE
# Replace longer names first, so @LAVD is not damaged by the @LAV replacement
for _name in sorted(COLORS, key=len, reverse=True):
    STYLE = STYLE.replace("@" + _name, COLORS[_name])