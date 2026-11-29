"""Main window: a pastel dashboard with a sidebar and Assistant, History and Settings pages."""
import html
import threading
from datetime import datetime, timezone

import psutil
from PySide6.QtCore import Qt, QThread, QTimer, Signal
from PySide6.QtWidgets import (
    QButtonGroup, QCheckBox, QFrame, QGridLayout, QHBoxLayout, QLabel, QLineEdit,
    QProgressBar, QPushButton, QScrollArea, QStackedWidget, QTextBrowser,
    QVBoxLayout, QWidget,
)

from core import agent, database
from core import tools as file_tools
from core.agent import execute, run_command
from core.speech import make_spoken, speak
from core.voice import Recorder, transcribe
from gui.orb import OrbWidget
from gui.styles import STYLE

# Quick actions run a tool directly (no AI), so they are instant and always reliable
QUICK_ACTIONS = [
    ("🔊  Volume up", "change_volume", {"direction": "up", "amount": 10}),
    ("🔉  Volume down", "change_volume", {"direction": "down", "amount": 10}),
    ("🔇  Mute", "set_mute", {"state": "on"}),
    ("🔔  Unmute", "set_mute", {"state": "off"}),
    ("☀️  Brighter", "change_brightness", {"direction": "up", "amount": 20}),
    ("🌙  Dimmer", "change_brightness", {"direction": "down", "amount": 20}),
    ("⏯️  Play / Pause", "media_control", {"action": "play_pause"}),
    ("📸  Screenshot", "take_screenshot", {}),
    ("🔋  Battery", "get_battery_info", {}),
    ("🕒  Time", "get_datetime", {}),
    ("📶  Wi-Fi settings", "open_settings", {"page": "wifi"}),
    ("🎧  Bluetooth", "open_settings", {"page": "bluetooth"}),
]


def _local_time(stamp: str) -> str:
    """Converts the database time (UTC) to a friendly local time."""
    try:
        moment = datetime.strptime(stamp, "%Y-%m-%d %H:%M:%S").replace(tzinfo=timezone.utc)
        return moment.astimezone().strftime("%d %b, %I:%M %p")
    except Exception:
        return stamp


def card_frame() -> QFrame:
    frame = QFrame()
    frame.setObjectName("card")
    return frame


def make_label(text: str, object_name: str = "") -> QLabel:
    label = QLabel(text)
    if object_name:
        label.setObjectName(object_name)
    return label


class Worker(QThread):
    """Runs any function in a background thread so the window never freezes."""
    announce = Signal(str)   # short line said before an action, e.g. "Opening WhatsApp."
    done = Signal(str)       # the final reply

    def __init__(self, func):
        super().__init__()
        self.func = func

    def run(self):
        try:
            result = self.func(self.announce.emit)
        except Exception as e:
            result = f"Something went wrong: {e}"
        self.done.emit(result)


class TranscribeWorker(QThread):
    """Converts speech to text in a separate thread."""
    done = Signal(str)

    def __init__(self, audio):
        super().__init__()
        self.audio = audio

    def run(self):
        try:
            text = transcribe(self.audio)
        except Exception as e:
            print("Transcription error:", e)
            text = ""
        self.done.emit(text)

class ChatView(QScrollArea):
    """Scrolling list of chat bubbles."""

    def __init__(self):
        super().__init__()
        self.setWidgetResizable(True)
        self.setFrameShape(QFrame.NoFrame)
        self.setHorizontalScrollBarPolicy(Qt.ScrollBarAlwaysOff)
        self.viewport().setAutoFillBackground(False)
        self.container = QWidget()
        self.container.setAutoFillBackground(False)
        self.rows = QVBoxLayout(self.container)
        self.rows.setContentsMargins(6, 6, 6, 6)
        self.rows.setSpacing(12)
        self.rows.addStretch()
        self.setWidget(self.container)

    def add_message(self, sender: str, text: str):
        is_user = sender == "You"
        stamp = datetime.now().strftime("%I:%M %p")
        body = html.escape(text).replace("\n", "<br>")
        bubble = QLabel(f"{body}<br><span style='color:#8A819E; font-size:8pt;'>{stamp}</span>")
        bubble.setTextFormat(Qt.RichText)
        bubble.setWordWrap(True)
        bubble.setTextInteractionFlags(Qt.TextSelectableByMouse)
        bubble.setMaximumWidth(540)
        color = "#E4D9FA" if is_user else "#E6F7EF"     # lavender for you, mint for the assistant
        bubble.setStyleSheet(f"background: {color}; border-radius: 16px; padding: 10px 14px;")
        line = QHBoxLayout()
        if is_user:
            line.addStretch()
            line.addWidget(bubble)
        else:
            line.addWidget(bubble)
            line.addStretch()
        self.rows.insertLayout(self.rows.count() - 1, line)
        QTimer.singleShot(60, self._scroll_to_end)

    def _scroll_to_end(self):
        bar = self.verticalScrollBar()
        bar.setValue(bar.maximum()) 

class MainWindow(QWidget):
    def __init__(self):
        super().__init__()
        self.setObjectName("root")
        self.setAttribute(Qt.WA_StyledBackground, True)
        self.setStyleSheet(STYLE)

        self.name = database.get_setting("name", "Nova")
        self.speak_enabled = database.get_setting("speak", "1") == "1"
        self.worker = None
        self.stt_worker = None
        self.recorder = Recorder()
        self.recording = False
        self.announced = False
        self.action_buttons = []

        self.setWindowTitle(f"{self.name} - AI Desktop Assistant")
        self.resize(1180, 740)
        self.setMinimumSize(980, 640)

        outer = QHBoxLayout(self)
        outer.setContentsMargins(16, 16, 16, 16)
        outer.setSpacing(16)
        outer.addWidget(self._build_sidebar())
        self.pages = QStackedWidget()
        self.pages.addWidget(self._build_assistant_page())   # page 0
        self.pages.addWidget(self._build_history_page())     # page 1
        self.pages.addWidget(self._build_settings_page())    # page 2
        outer.addWidget(self.pages, 1)

        self.chat.add_message(
            "Assistant",
            f"Hi, I'm {self.name}. Tell me what to do on your computer, by typing or by voice.",
        )

        self.stats_timer = QTimer(self)
        self.stats_timer.timeout.connect(self.update_stats)
        self.stats_timer.start(2000)
        self.update_stats()

    # ---------- building the pages ----------

    def _build_sidebar(self) -> QFrame:
        bar = QFrame()
        bar.setObjectName("sidebar")
        bar.setFixedWidth(76)
        col = QVBoxLayout(bar)
        col.setContentsMargins(10, 18, 10, 18)
        col.setSpacing(10)
        logo = QLabel("✨")
        logo.setAlignment(Qt.AlignCenter)
        logo.setStyleSheet("font-size: 22pt;")
        col.addWidget(logo)
        col.addSpacing(10)
        group = QButtonGroup(self)
        for index, (icon, tip) in enumerate([("💬", "Assistant"), ("🕘", "History"), ("⚙️", "Settings")]):
            button = QPushButton(icon)
            button.setObjectName("nav")
            button.setCheckable(True)
            button.setToolTip(tip)
            button.setChecked(index == 0)
            group.addButton(button)
            button.clicked.connect(lambda checked=False, i=index: self.show_page(i))
            col.addWidget(button)
        col.addStretch()
        return bar               