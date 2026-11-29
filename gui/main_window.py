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

    def _build_assistant_page(self) -> QWidget:
        page = QWidget()
        row = QHBoxLayout(page)
        row.setContentsMargins(0, 0, 0, 0)
        row.setSpacing(16)

        # ----- left side: orb card and chat card -----
        left = QVBoxLayout()
        left.setSpacing(16)

        orb_card = card_frame()
        orb_row = QHBoxLayout(orb_card)
        orb_row.setContentsMargins(24, 12, 24, 12)
        orb_row.setSpacing(24)
        self.orb = OrbWidget()
        orb_row.addWidget(self.orb)
        texts = QVBoxLayout()
        texts.addStretch()
        self.name_label = make_label(self.name, "name")
        self.status_label = make_label("Ready", "status")
        self.status_label.setWordWrap(True)
        tip = make_label('Try: "open youtube in chrome", "set volume to 40" or "find my dsa pdf"', "muted")
        tip.setWordWrap(True)
        texts.addWidget(self.name_label)
        texts.addWidget(self.status_label)
        texts.addWidget(tip)
        texts.addStretch()
        orb_row.addLayout(texts, 1)
        left.addWidget(orb_card)

        chat_card = card_frame()
        chat_col = QVBoxLayout(chat_card)
        chat_col.setContentsMargins(16, 16, 16, 16)
        chat_col.setSpacing(12)
        self.chat = ChatView()
        chat_col.addWidget(self.chat, 1)
        input_row = QHBoxLayout()
        input_row.setSpacing(10)
        self.input = QLineEdit()
        self.input.setPlaceholderText(f"Ask {self.name} or give a command...")
        self.input.returnPressed.connect(self.send_command)
        self.mic_btn = QPushButton("🎤")
        self.mic_btn.setObjectName("mic")
        self.mic_btn.setToolTip("Click to speak, click again to stop")
        self.mic_btn.clicked.connect(self.toggle_mic)
        self.send_btn = QPushButton("Send")
        self.send_btn.setObjectName("primary")
        self.send_btn.clicked.connect(self.send_command)
        input_row.addWidget(self.input, 1)
        input_row.addWidget(self.mic_btn)
        input_row.addWidget(self.send_btn)
        chat_col.addLayout(input_row)
        left.addWidget(chat_card, 1)
        row.addLayout(left, 1)

        # ----- right side: quick actions and live stats -----
        right = QVBoxLayout()
        right.setSpacing(16)

        actions_card = card_frame()
        actions_col = QVBoxLayout(actions_card)
        actions_col.setContentsMargins(18, 16, 18, 18)
        actions_col.setSpacing(12)
        actions_col.addWidget(make_label("Quick actions", "title"))
        grid = QGridLayout()
        grid.setSpacing(10)
        for i, (text, tool, args) in enumerate(QUICK_ACTIONS):
            button = QPushButton(text)
            button.setObjectName("action")
            button.clicked.connect(
                lambda checked=False, label=text, t=tool, a=args: self.run_quick(label, t, a)
            )
            self.action_buttons.append(button)
            grid.addWidget(button, i // 2, i % 2)
        actions_col.addLayout(grid)
        right.addWidget(actions_card)

        stats_card = card_frame()
        stats_col = QVBoxLayout(stats_card)
        stats_col.setContentsMargins(18, 16, 18, 18)
        stats_col.setSpacing(8)
        stats_col.addWidget(make_label("This laptop", "title"))
        self.cpu_label, self.cpu_bar = self._stat_row(stats_col, "CPU")
        self.ram_label, self.ram_bar = self._stat_row(stats_col, "RAM")
        self.bat_label, self.bat_bar = self._stat_row(stats_col, "Battery")
        right.addWidget(stats_card)
        right.addStretch()

        right_box = QWidget()
        right_box.setFixedWidth(320)
        right_box.setLayout(right)
        row.addWidget(right_box)
        return page

    def _stat_row(self, layout, text):
        label = QLabel(text)
        bar = QProgressBar()
        bar.setRange(0, 100)
        bar.setTextVisible(False)
        layout.addWidget(label)
        layout.addWidget(bar)
        return label, bar   

    def _build_history_page(self) -> QWidget:
        page = card_frame()
        col = QVBoxLayout(page)
        col.setContentsMargins(24, 20, 24, 20)
        col.setSpacing(12)
        top = QHBoxLayout()
        top.addWidget(make_label("History", "title"))
        top.addStretch()
        refresh = QPushButton("Refresh")
        refresh.clicked.connect(self.refresh_history)
        clear = QPushButton("Clear history")
        clear.clicked.connect(self.clear_history)
        top.addWidget(refresh)
        top.addWidget(clear)
        col.addLayout(top)
        self.history_view = QTextBrowser()
        col.addWidget(self.history_view, 1)
        return page

    def _build_settings_page(self) -> QWidget:
        page = card_frame()
        col = QVBoxLayout(page)
        col.setContentsMargins(24, 20, 24, 20)
        col.setSpacing(14)
        col.addWidget(make_label("Settings", "title"))

        col.addWidget(make_label("Assistant name", "muted"))
        name_row = QHBoxLayout()
        self.name_input = QLineEdit(self.name)
        save = QPushButton("Save name")
        save.clicked.connect(self.save_name)
        name_row.addWidget(self.name_input, 1)
        name_row.addWidget(save)
        col.addLayout(name_row)

        self.speak_box = QCheckBox("Speak the replies aloud")
        self.speak_box.setChecked(self.speak_enabled)
        self.speak_box.toggled.connect(self.set_speak)
        col.addWidget(self.speak_box)

        buttons = QHBoxLayout()
        test_voice = QPushButton("Test voice")
        test_voice.clicked.connect(lambda: speak(f"Hello, I am {self.name}. How can I help you?"))
        self.index_btn = QPushButton("Rebuild file index")
        self.index_btn.clicked.connect(self.rebuild_index)
        buttons.addWidget(test_voice)
        buttons.addWidget(self.index_btn)
        buttons.addStretch()
        col.addLayout(buttons)

        self.settings_note = make_label("", "muted")
        self.settings_note.setWordWrap(True)
        col.addWidget(self.settings_note)
        col.addStretch()
        col.addWidget(make_label("Local AI: Qwen2.5 1.5B (Ollama)   |   Voice: faster-whisper   |   Everything runs offline", "muted"))
        return page                  


    # ---------- small helpers ----------

    def show_page(self, index: int):
        self.pages.setCurrentIndex(index)
        if index == 1:
            self.refresh_history()

    def set_state(self, state: str, text: str):
        self.orb.set_state(state)
        self.status_label.setText(text)

    def set_idle(self):
        if self.orb.state == "speaking":     # do not overwrite a newer state
            self.set_state("idle", "Ready")

    def update_stats(self):
        cpu = int(psutil.cpu_percent(interval=None))
        ram = int(psutil.virtual_memory().percent)
        self.cpu_label.setText(f"CPU   {cpu}%")
        self.cpu_bar.setValue(cpu)
        self.ram_label.setText(f"RAM   {ram}%")
        self.ram_bar.setValue(ram)
        battery = psutil.sensors_battery()
        if battery is None:
            self.bat_label.setText("Battery   not available")
            self.bat_bar.setValue(0)
        else:
            percent = int(battery.percent)
            plugged = "  (charging)" if battery.power_plugged else ""
            self.bat_label.setText(f"Battery   {percent}%{plugged}")
            self.bat_bar.setValue(percent)

    def _set_busy(self, busy: bool):
        self.input.setEnabled(not busy)
        self.send_btn.setEnabled(not busy)
        self.mic_btn.setEnabled(not busy)
        for button in self.action_buttons:
            button.setEnabled(not busy)

    # ---------- running commands ----------

    def send_command(self):
        text = self.input.text().strip()
        if not text or self.worker is not None:
            return
        self.chat.add_message("You", text)
        self.input.clear()
        self._start_work(lambda announce: run_command(text, on_announce=announce), "Thinking...")

    def run_quick(self, label: str, tool: str, args: dict):
        if self.worker is not None:
            return
        self.chat.add_message("You", label.split("  ", 1)[-1])
        self._start_work(lambda announce: execute(tool, args), "Working on it...")

    def _start_work(self, func, status: str):
        self.announced = False
        self._set_busy(True)
        self.set_state("thinking", status)
        self.worker = Worker(func)
        self.worker.announce.connect(self.show_announcement)
        self.worker.done.connect(self.show_result)
        self.worker.finished.connect(self._on_worker_finished)
        self.worker.start()

    def show_announcement(self, message: str):
        self.announced = True
        self.status_label.setText(message)
        if self.speak_enabled:
            speak(message)

    def show_result(self, result: str):
        self.chat.add_message("Assistant", result)
        # We already said "Opening X." before the action, so skip "Opened X."
        already_said = self.announced and result.startswith("Opened")
        if self.speak_enabled and not already_said:
            spoken = make_spoken(result)
            speak(spoken)
            self.set_state("speaking", "Speaking...")
            # The orb "speaks" for about as long as the sentence takes to say
            QTimer.singleShot(min(15000, 700 + len(spoken) * 65), self.set_idle)
        else:
            self.set_state("idle", "Ready")

    def _on_worker_finished(self):
        self.worker = None
        self._set_busy(False)
        self.input.setFocus()

    # ---------- voice input ----------

    def toggle_mic(self):
        if self.worker is not None or self.stt_worker is not None:
            return
        if not self.recording:
            try:
                self.recorder.start()
            except Exception as e:
                self.set_state("idle", f"Microphone error: {e}")
                return
            self.recording = True
            self.mic_btn.setText("⏹")
            self.set_state("listening", "Listening... click ⏹ when you are done")
        else:
            audio = self.recorder.stop()
            self.recording = False
            self.mic_btn.setText("🎤")
            self.mic_btn.setEnabled(False)
            self.set_state("thinking", "Transcribing...")
            self.stt_worker = TranscribeWorker(audio)
            self.stt_worker.done.connect(self.on_transcribed)
            self.stt_worker.finished.connect(self._on_stt_finished)
            self.stt_worker.start()

    def on_transcribed(self, text: str):
        self.mic_btn.setEnabled(True)
        if not text:
            self.set_state("idle", "I didn't catch that. Please try again.")
            return
        self.input.setText(text)
        self.send_command()

    def _on_stt_finished(self):
        self.stt_worker = None

    # ---------- history and settings ----------

    def refresh_history(self):
        rows = database.load_history_rows(200)
        if not rows:
            self.history_view.setHtml("<p style='color:#8A819E;'>No history yet.</p>")
            return
        parts = []
        for role, content, created in rows:
            who = "You" if role == "user" else self.name
            color = "#8A6FDB" if role == "user" else "#3FA58A"
            body = html.escape(content).replace("\n", "<br>")
            parts.append(
                f"<p><b style='color:{color};'>{html.escape(who)}</b> "
                f"<span style='color:#8A819E;'>{_local_time(created)}</span><br>{body}</p>"
            )
        self.history_view.setHtml("".join(parts))
        bar = self.history_view.verticalScrollBar()
        bar.setValue(bar.maximum())

    def clear_history(self):
        database.clear_history()
        agent.HISTORY.clear()
        self.refresh_history()

    def save_name(self):
        new_name = self.name_input.text().strip() or "Nova"
        database.set_setting("name", new_name)
        self.name = new_name
        self.name_label.setText(new_name)
        self.setWindowTitle(f"{new_name} - AI Desktop Assistant")
        self.input.setPlaceholderText(f"Ask {new_name} or give a command...")
        self.settings_note.setText(f"Saved. The assistant is now called {new_name}.")

    def set_speak(self, enabled: bool):
        self.speak_enabled = enabled
        database.set_setting("speak", "1" if enabled else "0")

    def rebuild_index(self):
        self.index_btn.setEnabled(False)
        threading.Thread(
            target=database.build_index,
            args=(file_tools._get_drives(), file_tools.SKIP_DIRS),
            daemon=True,
        ).start()
        self.settings_note.setText("Rebuilding the file index in the background. This can take a few minutes.")    