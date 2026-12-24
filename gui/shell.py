"""Connects everything: controller, orb (compact mode), full window and tray icon."""
from PySide6.QtCore import QPointF, Qt
from PySide6.QtGui import QBrush, QColor, QIcon, QPainter, QPixmap, QRadialGradient
from PySide6.QtWidgets import QMenu, QSystemTrayIcon

from core import config
from gui.controller import AssistantController
from gui.main_window import MainWindow
from gui.overlay import OverlayWindow
from gui.hotkey import HotkeyListener


def make_icon() -> QIcon:
    """A small orb picture, drawn in code (used for the tray and the windows)."""
    pixmap = QPixmap(64, 64)
    pixmap.fill(Qt.transparent)
    painter = QPainter(pixmap)
    painter.setRenderHint(QPainter.Antialiasing)
    gradient = QRadialGradient(QPointF(26, 24), 42)
    gradient.setColorAt(0.0, QColor(255, 255, 255))
    gradient.setColorAt(0.3, QColor(249, 213, 236))
    gradient.setColorAt(0.65, QColor(205, 185, 247))
    gradient.setColorAt(1.0, QColor(168, 230, 207))
    painter.setPen(Qt.NoPen)
    painter.setBrush(QBrush(gradient))
    painter.drawEllipse(QPointF(32, 32), 28, 28)
    painter.end()
    return QIcon(pixmap)


class AppShell:
    def __init__(self, app, open_full: bool = False):
        self.app = app
        icon = make_icon()
        app.setWindowIcon(icon)

        self.controller = AssistantController()
        self.window = MainWindow(self.controller)
        self.overlay = OverlayWindow()
        c = self.controller

        # The controller tells the orb what to show
        c.state_changed.connect(self._on_state)
        c.wake_greeting.connect(self._on_wake)
        c.user_said.connect(self.overlay.set_user)
        c.announced.connect(lambda text: self.overlay.set_reply(text, autohide=False))
        c.assistant_said.connect(lambda text: self.overlay.set_reply(text, autohide=True))
        c.notice.connect(lambda text: self.overlay.set_reply(text, autohide=True))

        # The orb tells the controller what the user did
        self.overlay.orb_clicked.connect(c.toggle_listening)
        self.overlay.open_requested.connect(self.show_full)
        self.overlay.quit_requested.connect(app.quit)

        # Only one of the two is visible at a time
        self.window.visibility_changed.connect(lambda visible: self.overlay.setVisible(not visible))

        # Tray icon (so the app can be reopened or closed even when only the orb is visible)
        self.tray = None
        if QSystemTrayIcon.isSystemTrayAvailable():
            self.tray_menu = QMenu()
            self.tray_menu.addAction(f"Open {config.ASSISTANT_NAME}").triggered.connect(self.show_full)
            self.tray_menu.addAction("Quit").triggered.connect(app.quit)
            self.tray = QSystemTrayIcon(icon, app)
            self.tray.setContextMenu(self.tray_menu)
            self.tray.setToolTip(f"{config.ASSISTANT_NAME} - AI Desktop Assistant")
            self.tray.activated.connect(self._on_tray)
            self.tray.show()
        self.hotkey = HotkeyListener(config.HOTKEY)
        self.hotkey.pressed.connect(c.toggle_listening)
        self.hotkey.error.connect(lambda text: self.overlay.set_reply(text, autohide=True))
        self.hotkey.start()
        app.aboutToQuit.connect(lambda: (self.hotkey.stop(), self.hotkey.wait(1000)))
        app.aboutToQuit.connect(c.stop)
        c.start()

        if open_full:
            self.show_full()
        else:
            self.overlay.show()
            self.overlay.set_reply(f'Say "Hey {config.ASSISTANT_NAME}" or click the orb', autohide=True)

    def show_full(self):
        self.window.showNormal()
        self.window.raise_()
        self.window.activateWindow()

    def _on_tray(self, reason):
        if reason == QSystemTrayIcon.Trigger:
            self.show_full()

    def _on_state(self, state: str, text: str):
        self.overlay.orb.set_state(state)
        if state == "listening":
            self.overlay.set_user("")
        if state in ("listening", "thinking") and text:
            self.overlay.set_reply(text, autohide=False)

    def _on_wake(self, greeting: str):
        self.overlay.set_user("")
        self.overlay.set_reply(greeting, autohide=False)