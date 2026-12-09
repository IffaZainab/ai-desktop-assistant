"""Dark colour scheme with pastel accents, and the Qt style sheet for the whole app."""

COLORS = {
    "BG": "#16141D",         # window background (dark plum, not blue)
    "CARD": "#1F1C29",       # cards
    "SURFACE": "#2A2636",    # buttons and input box
    "SURFACEH": "#352F47",   # button hover
    "BORDER": "#2F2B3F",
    "TEXT": "#EDE8F7",
    "MUTED": "#9A93AE",
    "LAV": "#CDB9F7",        # pastel lavender (main accent)
    "LAVD": "#B9A2F0",
    "PINK": "#F9D5EC",
    "MINT": "#CFF1E3",
    "INK": "#241C3A",        # dark text used on pastel backgrounds
    "SCROLL": "#3A3450",
}

_TEMPLATE = """
QWidget { color: @TEXT; font-family: 'Segoe UI'; font-size: 10pt; }
QWidget#root { background: @BG; }
QFrame#card { background: @CARD; border: 1px solid @BORDER; border-radius: 18px; }
QLabel { background: transparent; }
QLabel#title { font-size: 12pt; font-weight: 700; }
QLabel#muted { color: @MUTED; }
QLabel#name { font-size: 16pt; font-weight: 700; color: @LAV; }
QLabel#status { color: @MUTED; }
QLabel#stat { color: @TEXT; min-width: 118px; }
QToolTip { background: @SURFACE; color: @TEXT; border: 1px solid @BORDER; padding: 4px; }

QPushButton { border: none; border-radius: 12px; padding: 9px 12px; background: @SURFACE; font-weight: 600; color: @TEXT; }
QPushButton:hover { background: @SURFACEH; }
QPushButton:disabled { background: @SURFACE; color: #5E5870; }
QPushButton#tab { color: @MUTED; padding: 10px; }
QPushButton#tab:checked { background: @LAV; color: @INK; }
QPushButton#primary { background: @LAV; color: @INK; padding: 10px 22px; border-radius: 18px; }
QPushButton#primary:hover { background: @LAVD; }
QPushButton#primary:disabled { background: @SURFACE; color: #5E5870; }
QPushButton#action { padding: 9px 6px; }

QLineEdit { background: @SURFACE; border: 1px solid @BORDER; border-radius: 18px; padding: 10px 16px; color: @TEXT; selection-background-color: @LAVD; }
QLineEdit:focus { border: 1px solid @LAV; }
QLineEdit:disabled { color: #5E5870; }

QProgressBar { background: @SURFACE; border: none; border-radius: 5px; min-height: 10px; max-height: 10px; }
QProgressBar::chunk { background: @LAV; border-radius: 5px; }

QScrollArea#chat { background: @CARD; border: none; }
QWidget#chatViewport, QWidget#chatContainer { background: @CARD; }
QScrollBar:vertical { width: 8px; background: transparent; margin: 0; }
QScrollBar::handle:vertical { background: @SCROLL; border-radius: 4px; min-height: 30px; }
QScrollBar::add-line:vertical, QScrollBar::sub-line:vertical { height: 0; }
QTextBrowser { background: @CARD; border: none; color: @TEXT; }
QMenu { background: @CARD; color: @TEXT; border: 1px solid @BORDER; border-radius: 10px; padding: 6px; }
QMenu::item { padding: 8px 20px; border-radius: 8px; }
QMenu::item:selected { background: @SURFACEH; }
"""

STYLE = _TEMPLATE
# Replace longer names first, so @LAVD is not damaged by the @LAV replacement
for _name in sorted(COLORS, key=len, reverse=True):
    STYLE = STYLE.replace("@" + _name, COLORS[_name])