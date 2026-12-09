"""Full window: dark dashboard.
Left: tabs, quick actions, laptop stats and the orb. Right: chat or history."""
import html
from datetime import datetime, timezone

import psutil
from PySide6.QtCore import Qt, QTimer, Signal
from PySide6.QtWidgets import (
    QButtonGroup, QFrame, QGridLayout, QHBoxLayout, QLabel, QLineEdit,
    QProgressBar, QPushButton, QScrollArea, QStackedWidget, QTextBrowser,
    QVBoxLayout, QWidget,
)

from core import agent, config, database
from gui.orb import OrbWidget

# Quick actions run a tool directly (no AI), so they are instant and reliable
QUICK_ACTIONS = [
    ("Volume up", "change_volume", {"direction": "up", "amount": 10}),
    ("Volume down", "change_volume", {"direction": "down", "amount": 10}),
    ("Mute", "set_mute", {"state": "on"}),
    ("Unmute", "set_mute", {"state": "off"}),
    ("Brighter", "change_brightness", {"direction": "up", "amount": 20}),
    ("Dimmer", "change_brightness", {"direction": "down", "amount": 20}),
    ("Screenshot", "take_screenshot", {}),
    ("Battery", "get_battery_info", {}),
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


class ChatView(QScrollArea):
    """Scrolling list of chat bubbles."""

    def __init__(self):
        super().__init__()
        self.setObjectName("chat")
        self.setWidgetResizable(True)
        self.setFrameShape(QFrame.NoFrame)
        self.setHorizontalScrollBarPolicy(Qt.ScrollBarAlwaysOff)
        self.viewport().setObjectName("chatViewport")
        self.viewport().setAttribute(Qt.WA_StyledBackground, True)
        self.container = QWidget()
        self.container.setObjectName("chatContainer")
        self.container.setAttribute(Qt.WA_StyledBackground, True)
        self.rows = QVBoxLayout(self.container)
        self.rows.setContentsMargins(10, 10, 10, 10)
        self.rows.setSpacing(12)
        self.rows.addStretch()
        self.setWidget(self.container)

    def add_message(self, sender: str, text: str):
        is_user = sender == "You"
        stamp = datetime.now().strftime("%I:%M %p")
        body = html.escape(text).replace("\n", "<br>")
        time_color = "#6B5C8E" if is_user else "#9A93AE"
        bubble = QLabel(f"{body}<br><span style='color:{time_color}; font-size:8pt;'>{stamp}</span>")
        bubble.setTextFormat(Qt.RichText)
        bubble.setWordWrap(True)
        bubble.setTextInteractionFlags(Qt.TextSelectableByMouse)
        bubble.setMaximumWidth(620)
        if is_user:
            style = "background: #CDB9F7; color: #241C3A;"
        else:
            style = "background: #2A2636; color: #EDE8F7;"
        bubble.setStyleSheet(style + " border-radius: 16px; padding: 10px 14px;")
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
    visibility_changed = Signal(bool)    # lets the orb hide while this window is open

    def __init__(self, controller):
        super().__init__()
        self.controller = controller
        self.setObjectName("root")
        self.setAttribute(Qt.WA_StyledBackground, True)
        self.name = config.ASSISTANT_NAME
        self.action_buttons = []

        self.setWindowTitle(f"{self.name} - AI Desktop Assistant")
        self.resize(1180, 800)
        self.setMinimumSize(1000, 720)

        outer = QHBoxLayout(self)
        outer.setContentsMargins(16, 16, 16, 16)
        outer.setSpacing(16)
        outer.addWidget(self._build_left_panel())
        self.pages = QStackedWidget()
        self.pages.addWidget(self._build_chat_page())      # page 0
        self.pages.addWidget(self._build_history_page())   # page 1
        outer.addWidget(self.pages, 1)

        self.chat.add_message("Assistant", config.GREETING)

        # Listen to the controller
        c = controller
        c.user_said.connect(lambda text: self.chat.add_message("You", text))
        c.assistant_said.connect(lambda text: self.chat.add_message("Assistant", text))
        c.wake_greeting.connect(lambda text: self.chat.add_message("Assistant", text))
        c.announced.connect(self.status_label.setText)
        c.notice.connect(self.status_label.setText)
        c.state_changed.connect(self.set_state)
        c.busy_changed.connect(self._set_busy)

        self.stats_timer = QTimer(self)
        self.stats_timer.timeout.connect(self.update_stats)
        self.stats_timer.start(2000)
        self.update_stats()

    # ---------- window events ----------

    def closeEvent(self, event):
        event.ignore()       # the app keeps running as the small orb
        self.hide()

    def showEvent(self, event):
        super().showEvent(event)
        self.visibility_changed.emit(True)

    def hideEvent(self, event):
        super().hideEvent(event)
        self.visibility_changed.emit(False)

    # ---------- building the window ----------

    def _build_left_panel(self) -> QWidget:
        panel = QWidget()
        panel.setFixedWidth(300)
        col = QVBoxLayout(panel)
        col.setContentsMargins(0, 0, 0, 0)
        col.setSpacing(12)

        tabs = QHBoxLayout()
        tabs.setSpacing(8)
        group = QButtonGroup(self)
        for index, text in enumerate(["Chat", "History"]):
            button = QPushButton(text)
            button.setObjectName("tab")
            button.setCheckable(True)
            button.setChecked(index == 0)
            group.addButton(button)
            button.clicked.connect(lambda checked=False, i=index: self.show_page(i))
            tabs.addWidget(button)
        col.addLayout(tabs)

        actions_card = card_frame()
        actions_col = QVBoxLayout(actions_card)
        actions_col.setContentsMargins(16, 14, 16, 16)
        actions_col.setSpacing(10)
        actions_col.addWidget(make_label("Quick actions", "title"))
        grid = QGridLayout()
        grid.setSpacing(8)
        for i, (text, tool, args) in enumerate(QUICK_ACTIONS):
            button = QPushButton(text)
            button.setObjectName("action")
            button.clicked.connect(
                lambda checked=False, label=text, t=tool, a=args: self.controller.run_quick(label, t, a)
            )
            self.action_buttons.append(button)
            grid.addWidget(button, i // 2, i % 2)
        actions_col.addLayout(grid)
        col.addWidget(actions_card)

        stats_card = card_frame()
        stats_col = QVBoxLayout(stats_card)
        stats_col.setContentsMargins(16, 14, 16, 16)
        stats_col.setSpacing(8)
        stats_col.addWidget(make_label("This laptop", "title"))
        self.cpu_label, self.cpu_bar = self._stat_row(stats_col, "CPU")
        self.ram_label, self.ram_bar = self._stat_row(stats_col, "RAM")
        self.bat_label, self.bat_bar = self._stat_row(stats_col, "Battery")
        col.addWidget(stats_card)

        col.addStretch(1)

        orb_card = card_frame()
        orb_col = QVBoxLayout(orb_card)
        orb_col.setContentsMargins(16, 14, 16, 14)
        orb_col.setSpacing(4)
        orb_row = QHBoxLayout()
        orb_row.addStretch()
        self.orb = OrbWidget(150)
        self.orb.clicked.connect(self.controller.toggle_listening)
        orb_row.addWidget(self.orb)
        orb_row.addStretch()
        orb_col.addLayout(orb_row)
        self.name_label = make_label(self.name, "name")
        self.name_label.setAlignment(Qt.AlignCenter)
        self.status_label = make_label("Click the orb to speak", "status")
        self.status_label.setAlignment(Qt.AlignCenter)
        self.status_label.setWordWrap(True)
        self.status_label.setMinimumHeight(40)
        orb_col.addWidget(self.name_label)
        orb_col.addWidget(self.status_label)
        col.addWidget(orb_card)
        return panel

    def _stat_row(self, layout, text):
        row = QHBoxLayout()
        label = QLabel(text)
        label.setObjectName("stat")
        bar = QProgressBar()
        bar.setRange(0, 100)
        bar.setTextVisible(False)
        row.addWidget(label)
        row.addWidget(bar, 1)
        layout.addLayout(row)
        return label, bar

    def _build_chat_page(self) -> QWidget:
        card = card_frame()
        col = QVBoxLayout(card)
        col.setContentsMargins(16, 16, 16, 16)
        col.setSpacing(12)
        self.chat = ChatView()
        col.addWidget(self.chat, 1)
        row = QHBoxLayout()
        row.setSpacing(10)
        self.input = QLineEdit()
        self.input.setPlaceholderText(f"Ask {self.name} or give a command...")
        self.input.returnPressed.connect(self.send_command)
        self.send_btn = QPushButton("Send")
        self.send_btn.setObjectName("primary")
        self.send_btn.clicked.connect(self.send_command)
        row.addWidget(self.input, 1)
        row.addWidget(self.send_btn)
        col.addLayout(row)
        return card

    def _build_history_page(self) -> QWidget:
        card = card_frame()
        col = QVBoxLayout(card)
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
        return card

    # ---------- small helpers ----------

    def show_page(self, index: int):
        self.pages.setCurrentIndex(index)
        if index == 1:
            self.refresh_history()

    def set_state(self, state: str, text: str):
        self.orb.set_state(state)
        self.status_label.setText(text)

    def _set_busy(self, busy: bool):
        self.input.setEnabled(not busy)
        self.send_btn.setEnabled(not busy)
        for button in self.action_buttons:
            button.setEnabled(not busy)
        if not busy:
            self.input.setFocus()

    def update_stats(self):
        if not self.isVisible():     # no need to update while only the orb is shown
            return
        cpu = int(psutil.cpu_percent(interval=None))
        ram = int(psutil.virtual_memory().percent)
        self.cpu_label.setText(f"CPU   {cpu}%")
        self.cpu_bar.setValue(cpu)
        self.ram_label.setText(f"RAM   {ram}%")
        self.ram_bar.setValue(ram)
        battery = psutil.sensors_battery()
        if battery is None:
            self.bat_label.setText("Battery   n/a")
            self.bat_bar.setValue(0)
        else:
            percent = int(battery.percent)
            self.bat_label.setText(f"Battery   {percent}%")
            self.bat_label.setToolTip("Charging" if battery.power_plugged else "On battery")
            self.bat_bar.setValue(percent)

    def send_command(self):
        text = self.input.text().strip()
        if not text:
            return
        self.input.clear()
        self.controller.submit_text(text)

    # ---------- history ----------

    def refresh_history(self):
        rows = database.load_history_rows(200)
        if not rows:
            self.history_view.setHtml("<p style='color:#9A93AE;'>No history yet.</p>")
            return
        parts = []
        for role, content, created in rows:
            who = "You" if role == "user" else self.name
            color = "#CDB9F7" if role == "user" else "#CFF1E3"
            body = html.escape(content).replace("\n", "<br>")
            parts.append(
                f"<p style='color:#EDE8F7;'><b style='color:{color};'>{html.escape(who)}</b> "
                f"<span style='color:#9A93AE;'>{_local_time(created)}</span><br>{body}</p>"
            )
        self.history_view.setHtml("".join(parts))
        bar = self.history_view.verticalScrollBar()
        bar.setValue(bar.maximum())

    def clear_history(self):
        database.clear_history()
        agent.HISTORY.clear()
        self.refresh_history()