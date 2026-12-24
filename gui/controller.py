"""The assistant controller: shared by the orb (compact mode) and the full window."""
import time

from PySide6.QtCore import QObject, QThread, QTimer, Signal

from core.agent import execute, run_command
from core.speech import is_speaking, make_spoken, speak, stop_speaking
from core.voice import VoiceListener
import winsound
from core.plugins import reminders
from core import config
from core.plugins import briefing
from core.proactive import Monitor


class Worker(QThread):
    """Runs a command in a background thread so the screen never freezes."""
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


class AssistantController(QObject):
    state_changed = Signal(str, str)    # orb state, status text
    user_said = Signal(str)             # what the user typed or said
    assistant_said = Signal(str)        # the reply
    announced = Signal(str)             # "Opening WhatsApp." (before the action)
    wake_greeting = Signal(str)         # "Hi Iffa. How can I help?"
    notice = Signal(str)                # short messages such as "I didn't catch that."
    busy_changed = Signal(bool)

    def __init__(self):
        super().__init__()
        self.busy = False
        self.state = "idle"
        self.worker = None
        self._announced = False
        self._speaking_since = 0.0

        self.listener = VoiceListener()
        self.listener.state_changed.connect(self._on_listener_state)
        self.listener.wake_detected.connect(self.wake_greeting)
        self.listener.transcript_ready.connect(self._on_transcript)
        self.listener.no_speech.connect(self._on_no_speech)
        self.listener.error.connect(self._on_listener_error)
        self.listener.farewell.connect(self.wake_greeting)     # goodbye is shown like the greeting
        self.listener.interrupted.connect(self._on_interrupt)        

        # Watches for the moment the assistant stops talking
        self.speak_timer = QTimer(self)
        self.speak_timer.setInterval(150)
        self.speak_timer.timeout.connect(self._check_speaking)
        self.speak_timer.start()

        self.reminder_timer = QTimer(self)
        self.reminder_timer.setInterval(1000)
        self.reminder_timer.timeout.connect(self._check_reminders)
        self.reminder_timer.start()

        self.monitor = Monitor()
        self.alert_timer = QTimer(self)
        self.alert_timer.setInterval(30000)
        self.alert_timer.timeout.connect(self._check_alerts)
        self.alert_timer.start()
        if config.AUTO_BRIEFING:
            QTimer.singleShot(15000, self._auto_briefing)        

    # ----- start and stop -----

    def start(self):
        self.listener.start()

    def stop(self):
        self.listener.stop()
        self.listener.wait(3000)

    # ----- things the windows can ask for -----

    def toggle_listening(self):
        """The orb was clicked: stop talking, or start listening."""
        if is_speaking():
            stop_speaking()          # clicking the orb while she talks = stop
            return
        if self.busy:
            return
        if not self.listener.isRunning():
            self.notice.emit("The microphone is not available.")
            return
        self.listener.request_manual()

    def submit_text(self, text: str):
        text = text.strip()
        if not text or self.worker is not None:     # a command is still running
            return
        stop_speaking()                             # a new command cuts off the old reply
        self.user_said.emit(text)
        self._run(lambda announce: run_command(text, on_announce=announce), "Thinking...")

    def run_quick(self, label: str, tool: str, args: dict):
        if self.busy:
            return
        self.user_said.emit(label)
        self._run(lambda announce: execute(tool, args), "Working on it...")

    # ----- running a command -----

    def _run(self, func, status: str):
        self._announced = False
        self._set_busy(True)
        self._set_state("thinking", status)
        self.worker = Worker(func)
        self.worker.announce.connect(self._on_announce)
        self.worker.done.connect(self._on_done)
        self.worker.finished.connect(self._on_worker_finished)
        self.worker.start()

    def _on_announce(self, message: str):
        self._announced = True
        self.announced.emit(message)
        speak(message)

    def _on_done(self, result: str):
        self.assistant_said.emit(result)
        # We already said "Opening X." before the action, so we skip "Opened X."
        if not (self._announced and result.startswith("Opened")):
            speak(make_spoken(result))
        self._speaking_since = time.time()
        self._set_state("speaking", "Speaking...")

    def _on_worker_finished(self):
        self.worker = None

    def _check_speaking(self):
        """When the assistant has finished talking, it goes back to listening."""
        if self.state == "speaking" and not is_speaking() and time.time() - self._speaking_since > 0.3:
            self._set_busy(False)
            self._set_state(*self.listener.current_state())

    # ----- messages from the microphone thread -----

    def _on_listener_state(self, state: str, text: str):
        if self.busy:        # a command is running, and its states are more important
            return
        self._set_state(state, text)

    def _on_interrupt(self):
        """The user said stop/okay/Nova while she was talking."""
        if self.worker is None:      # nothing is running, so we are free again
            self._set_busy(False)
            self._set_state(*self.listener.current_state())

    def _on_transcript(self, text: str):
        if self.worker is not None:
            self.notice.emit("Still working on the last command.")
            return
        self.submit_text(text)

    def _on_no_speech(self):
        self.notice.emit("I didn't catch that.")
        self._set_state("idle", self.listener.idle_text())

    def _on_listener_error(self, message: str):
        self.notice.emit(message)
        self._set_state("idle", message)

    # ----- small helpers -----

    def _set_busy(self, busy: bool):
        self.busy = busy
        self.listener.set_busy(busy)
        self.busy_changed.emit(busy)

    def _set_state(self, state: str, text: str):
        self.state = state
        self.state_changed.emit(state, text)

    def _check_reminders(self):
        """Every second: speak whatever timer, alarm or reminder is due."""
        for message in reminders.pop_due():
            winsound.PlaySound("SystemAsterisk", winsound.SND_ALIAS | winsound.SND_ASYNC)
            self.assistant_said.emit(message)
            speak(message)    

    def _check_alerts(self):
        """Battery warnings (only when nothing else is happening)."""
        if self.busy or is_speaking() or self.listener._mode == "record":
            return
        for message in self.monitor.check():
            self.assistant_said.emit(message)
            speak(message)

    def _auto_briefing(self):
        """Once a day, a short briefing when the app starts."""
        if briefing.done_today():
            return
        if self.busy:                                  # try again a bit later
            QTimer.singleShot(30000, self._auto_briefing)
            return
        self._run(lambda announce: execute("daily_briefing", {}), "Preparing your briefing...")            