"""Text to speech with instant stop (Windows SAPI, one permanent thread)."""
import queue
import re
import threading
from pathlib import Path

import time
from collections import deque

import pythoncom
import win32com.client

_queue = queue.Queue()
_pending = 0                 # sentences waiting or being spoken
_generation = 0              # stop_speaking() increases this; older sentences are dropped
_recent = []                 # text spoken since the queue was last empty
_lock = threading.Lock()
_history = deque(maxlen=8)   # (time, words) of what was said recently


def _worker():
    global _pending
    pythoncom.CoInitialize()
    try:
        voice = win32com.client.Dispatch("SAPI.SpVoice")
        # voice.Rate = 0     # -10 (slow) to 10 (fast), if you want to change the speed
    except Exception as e:
        print("Speech error:", e)
        voice = None

    while True:
        gen, text = _queue.get()
        try:
            if voice is not None and gen == _generation:
                voice.Speak(text, 1)                      # 1 = asynchronous
                while not voice.WaitUntilDone(80):        # check every 80 ms
                    if gen != _generation:                # stop_speaking() was called
                        voice.Speak("", 3)                # 3 = async + purge = stop now
                        break
        except Exception as e:
            print("Speech error:", e)
        finally:
            with _lock:
                _pending -= 1
                if _pending == 0:
                    _recent.clear()


threading.Thread(target=_worker, daemon=True).start()


def is_speaking() -> bool:
    """True while the assistant is talking or has sentences waiting."""
    with _lock:
        return _pending > 0


def speak(text: str):
    global _pending
    with _lock:
        _pending += 1                  # counted immediately
        _recent.append(text)
        _history.append((time.time(), set(re.findall(r"[a-z']+", text.lower()))))
        gen = _generation
    _queue.put((gen, text))


def stop_speaking():
    """Stops the current sentence and throws away everything that is waiting."""
    global _generation
    with _lock:
        _generation += 1


def spoken_words() -> set:
    """Words the assistant is saying right now (so it never mistakes its own 'okay' for you)."""
    with _lock:
        text = " ".join(_recent)
    return set(re.findall(r"[a-z']+", text.lower()))


def make_spoken(result: str) -> str:
    """Long lists and file paths are boring to hear, so this makes a short version."""
    text = result.strip()
    if text.startswith("Opened:"):
        return "Opened " + Path(text[len("Opened:"):].strip()).name
    lines = text.split("\n")
    if len(lines) > 3:
        return lines[0]
    return text[:400]

def looks_like_echo(text: str, window: float = 40.0) -> bool:
    """True if a short sentence only repeats what the assistant itself said just now."""
    words = re.findall(r"[a-z']+", text.lower())
    if not words or len(words) > 12:
        return False
    now = time.time()
    said = set()
    with _lock:
        for stamp, spoken in _history:
            if now - stamp < window:
                said |= spoken
    return sum(1 for w in words if w in said) / len(words) >= 0.8