"""Window control: close, minimize, maximize or restore any open app window,
and close just ONE tab of a browser window."""
import ctypes
import os
import time

import psutil
import pyautogui
import win32con
import win32gui
import win32process

from core import tools
from core.tools import APP_ALIASES

# Windows that belong to the desktop itself, not to real apps
IGNORED_CLASSES = {
    "Progman", "WorkerW", "Shell_TrayWnd", "Shell_SecondaryTrayWnd",
    "Windows.UI.Core.CoreWindow",
}

# Words that mean "the app we just worked with" instead of a real app name
GENERIC_WORDS = {"", "this", "it", "that", "current", "active", "app",
                 "application", "window", "program", "front"}

ACTION_WORDS = {
    "close": "close", "exit": "close", "quit": "close",
    "minimize": "minimize", "minimise": "minimize", "hide": "minimize",
    "maximize": "maximize", "maximise": "maximize", "fullscreen": "maximize",
    "restore": "restore", "show": "restore",
}

BROWSERS = {"chrome", "msedge", "firefox", "brave", "opera", "vivaldi"}

# Words that say nothing about WHICH app it is ("WPS Office" -> look for "wps")
SKIP_WORDS = {"microsoft", "office", "google", "windows", "the", "app"}


def _is_cloaked(hwnd) -> bool:
    """Background UWP apps are 'cloaked': Windows lists them, but they are not on screen."""
    cloaked = ctypes.c_int(0)
    try:
        ctypes.windll.dwmapi.DwmGetWindowAttribute(  # 14 = DWMWA_CLOAKED
            hwnd, 14, ctypes.byref(cloaked), ctypes.sizeof(cloaked)
        )
    except Exception:
        return False
    return cloaked.value != 0


def list_windows() -> list:
    """All real app windows, top-most first. Our own window is never included."""
    own_pid = os.getpid()
    found = []

    def handler(hwnd, _):
        try:
            if not win32gui.IsWindowVisible(hwnd):
                return
            title = win32gui.GetWindowText(hwnd).strip()
            if not title or win32gui.GetClassName(hwnd) in IGNORED_CLASSES:
                return
            style = win32gui.GetWindowLong(hwnd, win32con.GWL_EXSTYLE)
            if style & win32con.WS_EX_TOOLWINDOW or _is_cloaked(hwnd):
                return
            _, pid = win32process.GetWindowThreadProcessId(hwnd)
            if pid == own_pid:
                return
            try:
                process = psutil.Process(pid).name()
            except Exception:
                process = ""
            found.append({"hwnd": hwnd, "title": title, "process": process})
        except Exception:
            return

    win32gui.EnumWindows(handler, None)
    return found


def _proc(window: dict) -> str:
    return window["process"].lower().removesuffix(".exe")


def _label(window: dict) -> str:
    """A short, speakable name for a window."""
    process = _proc(window)
    if process in ("", "applicationframehost"):
        return window["title"][:30]
    return process


def _match(windows: list, query: str):
    """Process name is checked first (more reliable), then the window title."""
    for w in windows:
        if query in _proc(w):
            return w
    for w in windows:
        if query in w["title"].lower():
            return w
    return None


def _by_first_word(windows: list, name: str):
    """'wps office' / 'wps word' -> the window whose PROCESS name contains 'wps'.
    Only the first meaningful word is used, and only the process name is checked,
    so a wrong app is never matched by accident."""
    for word in name.split():
        if len(word) >= 3 and word not in SKIP_WORDS:
            for w in windows:
                if word in _proc(w):
                    return w
            return None
    return None


def _target_window(app_name: str, action: str):
    """Returns (window or None, all windows, was_generic)."""
    windows = list_windows()
    query = app_name.strip().lower()
    query = APP_ALIASES.get(query, query)
    generic = query in GENERIC_WORDS
    if generic:
        remembered = tools.LAST_OPENED          # what the assistant opened last
        if remembered:
            window = _match(windows, remembered) or _by_first_word(windows, remembered)
            if window:
                return window, windows, True
        if action == "close":                   # never guess when closing
            return None, windows, True
        return (windows[0] if windows else None), windows, True
    return _match(windows, query) or _by_first_word(windows, query), windows, False


def _bring_to_front(hwnd):
    ctypes.windll.user32.keybd_event(0x12, 0, 0, 0)  # tap Alt so Windows allows the focus change
    ctypes.windll.user32.keybd_event(0x12, 0, 2, 0)
    try:
        win32gui.SetForegroundWindow(hwnd)
    except Exception:
        pass


# ---------- browser tabs ----------

def _tab_items(hwnd):
    """The tabs of a browser window (uses Windows UI Automation)."""
    from pywinauto import Desktop
    return Desktop(backend="uia").window(handle=hwnd).descendants(control_type="TabItem")


def _has_tab(hwnd, query: str) -> bool:
    try:
        return any(query in item.window_text().lower() for item in _tab_items(hwnd))
    except Exception:
        return False


def _select_tab(hwnd, query: str) -> bool:
    """Clicks the tab whose title contains `query`, so it becomes the active tab."""
    try:
        for item in _tab_items(hwnd):
            if query in item.window_text().lower():
                item.click_input()
                time.sleep(0.5)
                return True
    except Exception:
        pass
    return False


def browser_tab_target(app_name: str, tab_only: bool = False):
    """Finds the browser window to close a TAB in.

    'close youtube'      -> (chrome window, 'youtube')   (the caller asks tab or window)
    'close chrome'       -> None                          (that means the whole browser)
    'close chrome tab'   -> (chrome window, '')           (active tab of that browser)
    'close this tab'     -> (top-most browser window, '')
    Anything else (normal apps, nothing found) -> None."""
    name = str(app_name).strip().lower()
    name = APP_ALIASES.get(name, name)
    generic = name in GENERIC_WORDS
    windows = list_windows()
    browsers = [w for w in windows if _proc(w) in BROWSERS]
    if tab_only and generic:
        return (browsers[0], "") if browsers else None

    window, _all, _generic = _target_window(name, "close")
    query = tools.LAST_OPENED if generic else name
    if window is not None:
        process = _proc(window)
        if process not in BROWSERS:
            return None
        if query and query not in process and process not in query:
            return window, query                        # a website, e.g. "youtube"
        return (window, "") if tab_only else None       # "close chrome tab" / "close chrome"
    if query and not any(query in _proc(w) for w in windows):
        for w in browsers:                              # maybe it is a background tab
            if _has_tab(w["hwnd"], query):
                return w, query
    return None


def close_tab(hwnd, query: str = "") -> str:
    """Closes ONE tab (Ctrl+W). With a query, that tab is selected first."""
    _bring_to_front(hwnd)
    time.sleep(0.5)
    if ctypes.windll.user32.GetForegroundWindow() != hwnd:
        return "I couldn't bring the browser to the front, so I didn't close anything."
    if query and query not in win32gui.GetWindowText(hwnd).lower():
        if not _select_tab(hwnd, query) or query not in win32gui.GetWindowText(hwnd).lower():
            return f"I couldn't find the {query} tab, so I didn't close anything."
    pyautogui.hotkey("ctrl", "w")
    return "Closed the tab."


# ---------- the tool ----------

def control_window(action: str, app_name: str = "") -> str:
    act = ACTION_WORDS.get(str(action).strip().lower().replace(" ", ""))
    if act is None:
        return "Should I close, minimize, maximize or restore it?"

    window, windows, generic = _target_window(str(app_name), act)
    if window is None:
        if generic and act == "close":
            return ("I'm not sure which app you mean. "
                    "Please say its name, like 'close chrome'.")
        names = ", ".join(dict.fromkeys(_label(w) for w in windows[:8]))
        if generic:
            return "I couldn't find an open app window."
        return f"I couldn't find an open window for '{app_name}'. Open apps: {names}."

    hwnd, label = window["hwnd"], _label(window)
    try:
        if act == "close":
            win32gui.PostMessage(hwnd, win32con.WM_CLOSE, 0, 0)  # polite close request
            return f"Asked {label} to close. If it has unsaved work, it may ask you to save first."
        if act == "minimize":
            win32gui.ShowWindow(hwnd, win32con.SW_MINIMIZE)
            return f"Minimized {label}."
        if act == "maximize":
            win32gui.ShowWindow(hwnd, win32con.SW_MAXIMIZE)
            _bring_to_front(hwnd)
            return f"Maximized {label}."
        win32gui.ShowWindow(hwnd, win32con.SW_RESTORE)
        _bring_to_front(hwnd)
        return f"Restored {label}."
    except Exception as e:
        return f"I couldn't do that with {label}: {e}"


WINDOW_TOOLS = {
    "control_window": control_window,
}