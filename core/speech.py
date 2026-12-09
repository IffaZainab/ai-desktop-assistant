import threading
from pathlib import Path

import pyttsx3

_engine_lock = threading.Lock()   # only one voice at a time
_pending = 0                      # sentences that are waiting or being spoken
_pending_lock = threading.Lock()


def _speak_worker(text: str):
    global _pending
    try:
        with _engine_lock:
            try:
                engine = pyttsx3.init()
                engine.say(text)
                engine.runAndWait()
                engine.stop()
            except Exception as e:
                print("Speech error:", e)
    finally:
        with _pending_lock:
            _pending -= 1


def is_speaking() -> bool:
    """True while the assistant is talking, so the microphone can ignore its own voice."""
    with _pending_lock:
        return _pending > 0


def speak(text: str):
    global _pending
    with _pending_lock:          # counted immediately, before the thread even starts
        _pending += 1
    threading.Thread(target=_speak_worker, args=(text,), daemon=True).start()


def make_spoken(result: str) -> str:
    """Long lists and file paths are boring to hear, so this makes a short version."""
    text = result.strip()
    if text.startswith("Opened:"):
        return "Opened " + Path(text[len("Opened:"):].strip()).name
    lines = text.split("\n")
    if len(lines) > 3:           # long list: only the first line
        return lines[0]
    return text[:400]