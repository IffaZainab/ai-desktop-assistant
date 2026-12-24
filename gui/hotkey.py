"""A global hotkey (works while any other app is in front), e.g. Ctrl+Alt+Space."""
import ctypes
import re
import time
from ctypes import wintypes

from PySide6.QtCore import QThread, Signal

MODIFIERS = {"alt": 0x1, "ctrl": 0x2, "control": 0x2, "shift": 0x4, "win": 0x8}
NAMED_KEYS = {"space": 0x20, "enter": 0x0D, "tab": 0x09, "esc": 0x1B}
WM_HOTKEY = 0x0312
MOD_NOREPEAT = 0x4000


def parse_hotkey(text: str):
    """'ctrl+alt+space' -> (modifiers, key code). None if it is not a valid hotkey."""
    modifiers, key = 0, None
    for part in (p.strip().lower() for p in str(text).split("+") if p.strip()):
        if part in MODIFIERS:
            modifiers |= MODIFIERS[part]
        elif part in NAMED_KEYS:
            key = NAMED_KEYS[part]
        elif re.fullmatch(r"f([1-9]|1[0-9]|2[0-4])", part):
            key = 0x70 + int(part[1:]) - 1
        elif len(part) == 1 and part.isalnum():
            key = ord(part.upper())
        else:
            return None
    if key is None or not modifiers:              # a hotkey needs at least one modifier
        return None
    return modifiers, key


class HotkeyListener(QThread):
    pressed = Signal()
    error = Signal(str)

    def __init__(self, text: str):
        super().__init__()
        self.text = text
        self._stop = False

    def stop(self):
        self._stop = True

    def run(self):
        parsed = parse_hotkey(self.text)
        if parsed is None:
            self.error.emit(f"'{self.text}' is not a valid hotkey. Example: ctrl+alt+space")
            return
        modifiers, key = parsed
        user32 = ctypes.windll.user32
        if not user32.RegisterHotKey(None, 1, modifiers | MOD_NOREPEAT, key):
            self.error.emit(f"The hotkey {self.text} is already used by another app.")
            return
        message = wintypes.MSG()
        try:
            while not self._stop:
                if user32.PeekMessageW(ctypes.byref(message), None, WM_HOTKEY, WM_HOTKEY, 1):
                    self.pressed.emit()
                else:
                    time.sleep(0.05)
        finally:
            user32.UnregisterHotKey(None, 1)