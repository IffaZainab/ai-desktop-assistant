"""Voice: wake word ("Hey mycroft"), continuous session, barge-in and speech to text."""
import json
import re
import threading
import time
from collections import deque
from difflib import get_close_matches

import numpy as np
import sounddevice as sd
from faster_whisper import WhisperModel
from PySide6.QtCore import QThread, Signal

from core import config
from core.speech import is_speaking, looks_like_echo, speak, spoken_words, stop_speaking

SAMPLE_RATE = 16000
BLOCK = 1600                  # 0.1 second of audio per read
INPUT_DEVICE = None           # None = default microphone

# Saying one of these while mycroft is talking makes her stop at once
INTERRUPT_WORDS = {"stop"}

# Saying one of these ends the conversation (back to "Hey mycroft" mode)
EXIT_PATTERN = re.compile(
    r"^(?:(?:okay|ok|alright|hey)\s+)?(?:mycroft\s+)?"
    r"(?:exit|goodbye|good bye|bye|bye bye|that'?s all|stop listening|deactivate)"
    r"(?:\s+(?:mycroft|now|please))?$"
)
FAREWELL = "Okay, goodbye."
WAKE_THRESHOLD = 0.5            # normal
WAKE_THRESHOLD_SPEAKING = 0.35  
WAKE_CHUNK = 1280               

# ---------- speech to text (Whisper) ----------

_model = None
_model_lock = threading.Lock()
_prompt_text = None
_vocabulary = None


def get_model():
    """Loads Whisper once. The first run downloads the model, so it needs internet once."""
    global _model
    with _model_lock:
        if _model is None:
            _model = WhisperModel(config.WHISPER_MODEL, device="cpu",
                                  compute_type="int8", cpu_threads=4)
    return _model


COMMAND_WORDS = [
    "volume", "brightness", "brighter", "bluetooth", "screenshot", "whatsapp", "youtube",
    "chrome", "minimize", "maximize", "restore", "battery", "unmute", "settings",
    "folder", "airplane", "downloads", "documents", "desktop", "search", "weather",
    "louder", "quieter", "dimmer", "capture",
]


def _installed_app_names() -> list:
    try:
        from core import tools
        return [a["name"] for a in tools._load_installed_apps()]
    except Exception:
        return []


def _prompt() -> str:
    """Hint text for Whisper: installed app names and typical commands."""
    global _prompt_text
    if _prompt_text is None:
        apps = [n for n in _installed_app_names() if len(n.split()) <= 3][:25]
        _prompt_text = (
            "Installed apps: " + ", ".join(apps) + ". "
            f"{config.ASSISTANT_NAME}, open Chrome. Open WhatsApp. Set volume to 40. "
            "Turn off Bluetooth. Brightness down. Take a screenshot. "
            "Minimize this app. Find my DSA PDF in Downloads."
        )
    return _prompt_text


def _prepare(audio):
    """Cleans the recording: removes the DC offset and makes quiet recordings louder."""
    audio = np.asarray(audio, dtype=np.float32).flatten()
    if audio.size < SAMPLE_RATE * 0.4:
        return None
    audio = audio - float(np.mean(audio))
    peak = float(np.max(np.abs(audio)))
    if peak < 0.01:
        return None
    if peak < 0.6:
        audio = audio * min(0.8 / peak, 20.0)
    return audio


_PHRASE_FIXES = [
    (r"\bwhat'?s\s*app\b", "whatsapp"),
    (r"\bwats\s*app\b", "whatsapp"),
    (r"\bblue\s+tooth\b", "bluetooth"),
    (r"\bscreen\s+shot\b", "screenshot"),
    (r"\byou\s+tube\b", "youtube"),
    (r"\bwi[\s-]+fi\b", "wifi"),
]
_JUNK = {"thank you", "thanks for watching", "thank you for watching", "you"}
# "okay open chrome" -> "open chrome"  ("stop" is not removed, because "stop the music" is a command)
_LEADING_FILLER = re.compile(r"^(?:(?:okay|ok|enough|wait|quiet)\b[\s,.!:-]*)+", re.IGNORECASE)


def _normalize(text: str) -> str:
    return re.sub(r"\s+", " ", re.sub(r"[^a-z' ]", " ", text.lower())).strip()


def _get_vocabulary() -> list:
    global _vocabulary
    if _vocabulary is None:
        words = set(COMMAND_WORDS)
        for name in _installed_app_names():
            first = name.split()[0].lower() if name.split() else ""
            if first.isalpha():
                words.add(first)
        _vocabulary = [w for w in words if len(w) >= 5]
    return _vocabulary


def fix_transcript(text: str) -> str:
    """Removes the wake word and repairs common recognition mistakes."""
    text = text.strip()
    if re.sub(r"[^a-z ]", "", text.lower()).strip() in _JUNK:
        return ""
    names = "|".join(re.escape(n.lower()) for n in [config.ASSISTANT_NAME, *config.WAKE_ALIASES])
    text = re.sub(rf"^(?:hey|hi|okay|ok)?[\s,]*(?:{names})\b[\s,.!:-]*", "", text, flags=re.IGNORECASE)
    text = _LEADING_FILLER.sub("", text)
    if _normalize(text) in INTERRUPT_WORDS:      # just "stop" or "okay": nothing to do
        return ""
    for pattern, replacement in _PHRASE_FIXES:
        text = re.sub(pattern, replacement, text, flags=re.IGNORECASE)
    vocabulary = _get_vocabulary()

    def repair(match):
        word = match.group(0)
        if word.lower() in vocabulary:
            return word
        close = get_close_matches(word.lower(), vocabulary, n=1, cutoff=0.84)
        return close[0] if close else word

    return re.sub(r"[A-Za-z]{5,}", repair, text).strip()


def transcribe(audio) -> str:
    """Converts a recording (float32, 16 kHz, mono) to text."""
    audio = _prepare(audio)
    if audio is None:
        return ""
    segments, _info = get_model().transcribe(
        audio,
        language="en",
        beam_size=5,
        temperature=0.0,
        condition_on_previous_text=False,
        vad_filter=True,
        vad_parameters={"min_silence_duration_ms": 500},
        initial_prompt=_prompt(),
        without_timestamps=True,
    )
    return fix_transcript(" ".join(s.text.strip() for s in segments))


# ---------- always-listening thread ----------

class VoiceListener(QThread):
    """Listens to the microphone all the time.

    Not in a session : waits for "Hey mycroft".
    In a session     : records every sentence you say, until you say "exit".
    While talking    : keeps listening for stop words and stops at once.
    """

    state_changed = Signal(str, str)    # orb state, status text
    wake_detected = Signal(str)         # greeting text
    farewell = Signal(str)              # goodbye text
    interrupted = Signal()              # the user stopped mycroft while she was talking
    transcript_ready = Signal(str)      # what the user said
    no_speech = Signal()
    error = Signal(str)

    def __init__(self):
        super().__init__()
        self.busy = False               # set while a command runs or mycroft is talking
        self.wake_ready = False
        self._stop = False
        self._manual = False            # the orb was clicked
        self._session = False           # True = no wake word needed
        self._mode = "wait"             # wait, greeting or record
        self._quiet_until = 0.0
        self._last_activity = time.time()
        self._was_speaking = False
        self._noise = deque(maxlen=60)  # recent loudness, to know the background noise
        self._preroll = deque(maxlen=10)    # the last second of audio (so we never cut the first word)
        self._blocks = []
        self._heard = False
        self._voiced_run = 0
        self._silence = 0
        self._onset = 0
        self._wait_limit = 6.0
        self._threshold = 0.012
        self._stream = None
        self._detector = None           # listens for "Hey mycroft"
        self._interrupter = None        # listens for stop words while mycroft talks
        self._wake_buf = np.zeros(0, dtype=np.int16)
        self._stop_hits = 0
       

    # ----- called from the window (GUI thread) -----

    def request_manual(self):
        self._manual = True

    def set_busy(self, busy: bool):
        self.busy = busy

    def stop(self):
        self._stop = True

    def idle_text(self) -> str:
        if self._session:
            return 'Listening... say "exit" to stop'
        if self.wake_ready:
            return f'Say "Hey {config.ASSISTANT_NAME}" or click the orb'
        return "Click the orb to speak"

    def current_state(self):
        """(orb state, text) that matches what the microphone is doing right now."""
        if self._mode == "record":
            return "listening", "Listening..."
        return "idle", self.idle_text()

    # ----- the listening loop -----

    def run(self):
        try:
            self._stream = sd.InputStream(samplerate=SAMPLE_RATE, channels=1, dtype="int16",
                                          blocksize=BLOCK, device=INPUT_DEVICE)
            self._stream.start()
        except Exception as e:
            self.error.emit(f"Microphone error: {e}")
            return
        self.state_changed.emit("idle", "Loading the wake word...")
        self._detector, self._interrupter = self._make_recognizers()
        self.wake_ready = self._detector is not None
        self._after_command()
        self.state_changed.emit("idle", self.idle_text())
        try:
            while not self._stop:
                data, _overflow = self._stream.read(BLOCK)
                self._handle(data[:, 0])
        except Exception as e:
            self.error.emit(f"Audio error: {e}")
        finally:
            try:
                self._stream.stop()
                self._stream.close()
            except Exception:
                pass

    def _make_recognizers(self):
        detector = interrupter = None
        try:
            import openwakeword
            from openwakeword.model import Model as WakeModel
            try:
                detector = WakeModel(wakeword_models=[config.WAKE_MODEL], inference_framework="onnx")
            except Exception:
                openwakeword.utils.download_models()
                detector = WakeModel(wakeword_models=[config.WAKE_MODEL], inference_framework="onnx")
        except Exception as e:
            self.error.emit(f"Wake word is off ({e}). You can still click the orb to talk.")
        try:
            from vosk import KaldiRecognizer, Model, SetLogLevel
            SetLogLevel(-1)
            model = Model(lang="en-us")
            interrupter = KaldiRecognizer(model, SAMPLE_RATE, json.dumps(["stop", "[unk]"]))
            interrupter.SetWords(True)
        except Exception as e:
            self.error.emit(f"Stop word is off ({e}).")
        return detector, interrupter
    
    def _handle(self, block):
        now = time.time()
        rms = float(np.sqrt(np.mean((block.astype(np.float32) / 32768.0) ** 2)))
        self._preroll.append(block.copy())

        # 1) mycroft is talking: the microphone stays on, but only for stop words
        if is_speaking() and self._mode != "record":
            self._was_speaking = True
            self._quiet_until = now + 1.2
            self._manual = False
            if self._wake_hit(block, WAKE_THRESHOLD_SPEAKING) or self._heard_stop(block):
                self._interrupted()
            return

        if self._was_speaking:               # she just finished: forget her own echo
            self._was_speaking = False
            self._preroll.clear()
            self._last_activity = now

        if now < self._quiet_until:
            return

        # 2) a command is being recorded
        if self._mode == "greeting":         # the greeting has finished, so start recording
            self._start_recording()
            return
        if self._mode == "record":
            self._record(block, rms)
            return

        # 3) waiting
        if self.busy:                        # a command is running
            self._manual = False
            return
        if self._manual:                     # the orb was clicked
            self._manual = False
            self._session = True
            self._last_activity = now
            self._start_recording()
            return
        self._noise.append(rms)
        if self._session:
            self._listen_in_session(rms, now)
        elif self._wake_hit(block, WAKE_THRESHOLD):
            self._begin_session()

    # ----- session -----

    def _begin_session(self):
        self._session = True
        self._last_activity = time.time()
        self._mode = "greeting"
        speak(config.GREETING)               # called here so that is_speaking() is true at once
        self.wake_detected.emit(config.GREETING)
        self.state_changed.emit("speaking", config.GREETING)

    def _end_session(self, message: str):
        self._session = False
        self._mode = "wait"
        self._onset = 0
        self._reset_detectors()
        speak(message)
        self.farewell.emit(message)
        self.state_changed.emit("speaking", message)

    def _listen_in_session(self, rms, now):
        """No wake word: start recording as soon as someone starts talking."""
        timeout = getattr(config, "SESSION_TIMEOUT", 0)
        if timeout and now - self._last_activity > timeout:
            self._end_session("I'll go quiet now.")
            return
        if rms > self._speech_threshold(3.5, 0.02):
            self._onset += 1
        else:
            self._onset = 0
        if self._onset >= 3:                 # 0.3 seconds of voice in a row
            self._onset = 0
            self._start_recording(preroll=8, heard=True)

    # ----- barge-in -----

    def _wake_hit(self, block, threshold) -> bool:
        """Audio openWakeWord ko deta hai. True agar 'Hey Mycroft' suna gaya."""
        if self._detector is None:
            return False
        self._wake_buf = np.concatenate([self._wake_buf, block])
        hit = False
        while len(self._wake_buf) >= WAKE_CHUNK:
            chunk, self._wake_buf = self._wake_buf[:WAKE_CHUNK], self._wake_buf[WAKE_CHUNK:]
            scores = self._detector.predict(chunk)
            if max(scores.values(), default=0.0) >= threshold:
                hit = True
        if hit:
            self._reset_detectors()
        return hit

    def _heard_stop(self, block) -> bool:
        """'stop' counts when it is heard in two blocks in a row (about 0.2 seconds)."""
        rec = self._interrupter
        if rec is None or "stop" in spoken_words():      # never react to her own voice
            return False
        if rec.AcceptWaveform(block.tobytes()):
            text = json.loads(rec.Result()).get("text", "").strip()
            self._stop_hits = 0
            return text == "stop"
        partial = json.loads(rec.PartialResult()).get("partial", "").strip()
        self._stop_hits = self._stop_hits + 1 if partial == "stop" else 0
        return self._stop_hits >= 2

    def _reset_detectors(self):
        self._wake_buf = np.zeros(0, dtype=np.int16)
        self._stop_hits = 0
        if self._detector is not None:
            self._detector.reset()
        if self._interrupter is not None:
            self._interrupter.Reset()   


    def _interrupted(self):
        stop_speaking()
        self._quiet_until = 0.0
        self._last_activity = time.time()
        # In a session, go straight to listening for the next command.
        # (During the greeting, the normal flow starts recording by itself.)
        if self._session and self._mode != "greeting":
            self._start_recording(preroll=4, wait_limit=4.0)
        self.interrupted.emit()


    # ----- recording -----

    def _speech_threshold(self, factor: float = 3.0, floor: float = 0.010) -> float:
        noise = float(np.percentile(self._noise, 20)) if len(self._noise) >= 10 else 0.004
        return max(floor, noise * factor)

    def _start_recording(self, preroll: int = 0, wait_limit: float = 6.0, heard: bool = False):
        self._mode = "record"
        self._blocks = list(self._preroll)[-preroll:] if preroll else []
        self._heard = heard
        self._voiced_run = 0
        self._silence = 0
        self._wait_limit = wait_limit
        self._threshold = self._speech_threshold()
        self.state_changed.emit("listening", "Listening...")

    def _record(self, block, rms):
        self._blocks.append(block.copy())
        if self._manual:                     # the orb was clicked again: stop now
            self._manual = False
            self._finish(manual=True)
            return
        if rms > self._threshold:
            self._voiced_run += 1
            if self._voiced_run >= 2:
                self._heard = True
            self._silence = 0
        else:
            self._voiced_run = 0
            if self._heard:
                self._silence += 1
        seconds = len(self._blocks) * BLOCK / SAMPLE_RATE
        if self._heard and self._silence >= 10:             # one second of silence after speaking
            self._finish()
        elif not self._heard and seconds > self._wait_limit:  # nobody spoke
            self._finish()
        elif seconds > 15:
            self._finish()

    def _finish(self, manual=False):
        blocks = self._blocks
        heard = self._heard or manual
        self._blocks = []
        self._mode = "wait"
        if not heard or not blocks:
            self._after_command()
            self._nothing_heard()
            return
        audio = np.concatenate(blocks).astype(np.float32) / 32768.0
        self.state_changed.emit("thinking", "Transcribing...")
        try:
            text = transcribe(audio)
        except Exception as e:
            self.error.emit(f"Speech recognition failed: {e}")
            text = ""
        self._after_command()
        if text and looks_like_echo(text):       # it was only her own voice coming back
            text = ""        
        if text and EXIT_PATTERN.match(_normalize(text)):
            self._end_session(FAREWELL)
        elif text:
            self._last_activity = time.time()
            self.busy = True                 # the controller will clear this when the reply has been spoken
            self.transcript_ready.emit(text)
        else:
            self._nothing_heard()

    def _nothing_heard(self):
        if self._session:                    # stay quiet and keep listening
            self.state_changed.emit("idle", self.idle_text())
        else:
            self.no_speech.emit()

    def _after_command(self):
        """Drops audio recorded while we were busy and resets the recognizers."""
        try:
            available = self._stream.read_available
            if available > 0:
                self._stream.read(available)
        except Exception:
            pass
        self._reset_detectors()
        self._noise.clear()
        self._preroll.clear()
        self._onset = 0
        self._quiet_until = time.time() + 0.3