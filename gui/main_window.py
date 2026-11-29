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