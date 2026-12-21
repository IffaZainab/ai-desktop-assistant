"""Compact mode: a small orb at the bottom-right of the screen with a bubble above it."""
from PySide6.QtCore import Qt, QTimer, Signal
from PySide6.QtGui import QGuiApplication
from PySide6.QtWidgets import QFrame, QHBoxLayout, QLabel, QMenu, QPushButton, QVBoxLayout, QWidget

from gui.orb import OrbWidget

MARGIN = 24        # distance from the screen edges
MAX_LINES = 4      # long replies are shortened here; the full window shows everything


class OverlayWindow(QWidget):
    open_requested = Signal()
    quit_requested = Signal()
    orb_clicked = Signal()

    def __init__(self):
        super().__init__(None, Qt.FramelessWindowHint | Qt.WindowStaysOnTopHint | Qt.Tool)
        self.setAttribute(Qt.WA_TranslucentBackground, True)
        self.setAttribute(Qt.WA_ShowWithoutActivating, True)   # never steals the keyboard focus
        self.setFixedWidth(380)

        root = QVBoxLayout(self)
        root.setContentsMargins(0, 0, 0, 0)
        root.setSpacing(8)

        # The bubble: what you said (small) and the reply (bigger)
        self.card = QFrame()
        self.card.setObjectName("overlayCard")
        self.card.setFixedWidth(360)
        self.card.setStyleSheet(
            "QFrame#overlayCard { background: rgba(31, 28, 41, 242);"
            " border: 1px solid #3A3450; border-radius: 18px; }"
        )
        card_col = QVBoxLayout(self.card)
        card_col.setContentsMargins(16, 12, 16, 12)
        card_col.setSpacing(4)
        self.user_label = QLabel()
        self.user_label.setObjectName("muted")
        self.user_label.setWordWrap(True)
        self.reply_label = QLabel()
        self.reply_label.setWordWrap(True)
        self.reply_label.setStyleSheet("font-size: 11pt;")
        card_col.addWidget(self.user_label)
        card_col.addWidget(self.reply_label)
        self.card.hide()
        root.addWidget(self.card, 0, Qt.AlignRight)

        # The orb and the "Open" button
        row = QHBoxLayout()
        row.setSpacing(10)
        row.addStretch()
        self.orb = OrbWidget(120)
        self.orb.clicked.connect(self.orb_clicked)
        row = QHBoxLayout()
        row.setSpacing(10)
        row.addStretch()
        self.orb = OrbWidget(120)
        self.orb.clicked.connect(self.orb_clicked)
        row.addWidget(self.orb)
        root.addLayout(row)
        row.addWidget(self.orb)
        root.addLayout(row)

        self.hide_timer = QTimer(self)
        self.hide_timer.setSingleShot(True)
        self.hide_timer.timeout.connect(self.clear_card)
        self.reanchor()

    # ----- the bubble -----

    def set_user(self, text: str):
        self.user_label.setText(f"You: {text}" if text else "")
        self.hide_timer.stop()
        self._update_card()

    def set_reply(self, text: str, autohide: bool = True):
        self.reply_label.setText(self._shorten(text))
        self._update_card()
        if autohide and text:
            self.hide_timer.start(max(7000, 3000 + len(text) * 50))
        else:
            self.hide_timer.stop()

    def clear_card(self):
        self.user_label.setText("")
        self.reply_label.setText("")
        self._update_card()

    def _update_card(self):
        has_user = bool(self.user_label.text())
        has_reply = bool(self.reply_label.text())
        self.user_label.setVisible(has_user)
        self.reply_label.setVisible(has_reply)
        self.card.setVisible(has_user or has_reply)
        QTimer.singleShot(0, self.reanchor)

    @staticmethod
    def _shorten(text: str) -> str:
        lines = text.strip().split("\n")
        if len(lines) > MAX_LINES:
            lines = lines[:MAX_LINES] + ["..."]
        text = "\n".join(lines)
        return text if len(text) <= 320 else text[:317] + "..."

    # ----- position: bottom-right corner, above the taskbar -----

    def reanchor(self):
        self.adjustSize()
        area = QGuiApplication.primaryScreen().availableGeometry()
        self.move(area.right() - self.width() - MARGIN + 1,
                  area.bottom() - self.height() - MARGIN + 1)

    def contextMenuEvent(self, event):
        menu = QMenu(self)
        open_action = menu.addAction("Open full window")
        quit_action = menu.addAction("Quit")
        chosen = menu.exec(event.globalPos())
        if chosen == open_action:
            self.open_requested.emit()
        elif chosen == quit_action:
            self.quit_requested.emit()