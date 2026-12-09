"""Voice: wake word ("Hey Nova"), command recording and speech to text."""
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
from core.speech import is_speaking, speak

SAMPLE_RATE = 16000
BLOCK = 1600                  # 0.1 second of audio per read
INPUT_DEVICE = None           # None = default microphone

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
    """Hint text for Whisper: installed app names and typical commands.
    Whisper then prefers these spellings, which fixes many mistakes."""
    global _prompt_text
    if _prompt_text is None:
        apps = [n for n in _installed_app_names() if len(n.split()) <= 3][:25]
        # The most important text goes last, because Whisper keeps the end of a long prompt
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
    if peak < 0.01:                      # only silence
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
    if re.sub(r"[^a-z ]", "", text.lower()).strip() in _JUNK:   # Whisper invents these on silence
        return ""
    name = re.escape(config.ASSISTANT_NAME.lower())
    text = re.sub(rf"^(?:hey|hi|okay|ok)?[\s,]*{name}\b[\s,.!:-]*", "", text, flags=re.IGNORECASE)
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
    wait -> wake word heard -> greeting -> record until silence -> transcribe."""

    state_changed = Signal(str, str)    # orb state, status text
    wake_detected = Signal(str)         # greeting text
    transcript_ready = Signal(str)      # what the user said
    no_speech = Signal()
    error = Signal(str)

    def __init__(self):
        super().__init__()
        self.busy = False               # set while a command runs or Nova is talking
        self.wake_ready = False
        self._stop = False
        self._manual = False            # the orb was clicked
        self._mode = "wait"             # wait, greeting or record
        self._quiet_until = 0.0
        self._noise = deque(maxlen=60)  # recent loudness, to know the background noise
        self._blocks = []
        self._heard = False
        self._voiced_run = 0
        self._silence = 0
        self._threshold = 0.012
        self._stream = None
        self._detector = None
        self._wake_words = {config.ASSISTANT_NAME.lower()} | {a.lower() for a in config.WAKE_ALIASES}

    # ----- called from the window (GUI thread) -----

    def request_manual(self):
        self._manual = True

    def set_busy(self, busy: bool):
        self.busy = busy

    def stop(self):
        self._stop = True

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
        self._detector = self._make_detector()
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

    def idle_text(self) -> str:
        if self.wake_ready:
            return f'Say "Hey {config.ASSISTANT_NAME}" or click the orb'
        return "Click the orb to speak"

    def _make_detector(self):
        try:
            from vosk import KaldiRecognizer, Model, SetLogLevel
            SetLogLevel(-1)
            model = Model(lang="en-us")      # small English model, downloaded once
            phrases = []
            for word in sorted(self._wake_words):
                phrases += [word, f"hey {word}", f"okay {word}", f"ok {word}"]
            # Listening only for these phrases (plus "[unk]" for everything else) is much more accurate
            return KaldiRecognizer(model, SAMPLE_RATE, json.dumps(phrases + ["[unk]"]))
        except Exception as e:
            self.error.emit(f"Wake word is off ({e}). You can still click the orb to talk.")
            return None

    def _handle(self, block):
        now = time.time()
        if is_speaking():                    # never listen to our own voice
            self._quiet_until = now + 0.5
            self._manual = False
            return
        if now < self._quiet_until:
            return
        rms = float(np.sqrt(np.mean((block.astype(np.float32) / 32768.0) ** 2)))

        if self._mode == "greeting":         # the greeting has finished, so start recording
            self._start_recording()
            return
        if self._mode == "record":
            self._record(block, rms)
            return

        # mode == "wait"
        if self.busy:
            self._manual = False
            return
        if self._manual:
            self._manual = False
            self._start_recording()
            return
        self._noise.append(rms)
        if self._detector is not None and self._heard_wake_word(block):
            self._mode = "greeting"
            speak(config.GREETING)           # this call is made here so that is_speaking() is true at once
            self.wake_detected.emit(config.GREETING)
            self.state_changed.emit("speaking", config.GREETING)

    def _heard_wake_word(self, block) -> bool:
        rec = self._detector
        if rec.AcceptWaveform(block.tobytes()):
            text = json.loads(rec.Result()).get("text", "")
        else:
            text = json.loads(rec.PartialResult()).get("partial", "")
        if self._wake_words & set(text.split()):
            rec.Reset()
            return True
        return False

    def _start_recording(self):
        self._mode = "record"
        self._blocks = []
        self._heard = False
        self._voiced_run = 0
        self._silence = 0
        noise = float(np.percentile(self._noise, 20)) if len(self._noise) >= 10 else 0.004
        self._threshold = max(0.010, noise * 3.0)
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
        if self._heard and self._silence >= 10:        # one second of silence after speaking
            self._finish()
        elif not self._heard and seconds > 6:          # nobody spoke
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
            self.no_speech.emit()
            return
        audio = np.concatenate(blocks).astype(np.float32) / 32768.0
        self.state_changed.emit("thinking", "Transcribing...")
        try:
            text = transcribe(audio)
        except Exception as e:
            self.error.emit(f"Speech recognition failed: {e}")
            text = ""
        self._after_command()
        if text:
            self.busy = True                 # the controller will clear this when the reply has been spoken
            self.transcript_ready.emit(text)
        else:
            self.no_speech.emit()

    def _after_command(self):
        """Drops audio recorded while we were busy and resets the wake word detector."""
        try:
            available = self._stream.read_available
            if available > 0:
                self._stream.read(available)
        except Exception:
            pass
        if self._detector is not None:
            self._detector.Reset()
        self._noise.clear()
        self._quiet_until = time.time() + 0.3