"""Start the assistant automatically when Windows starts (a Run entry for the current user)."""
import sys
from pathlib import Path

from core.registry import tool

try:
    import winreg
except ImportError:          # not Windows
    winreg = None

RUN_KEY = r"Software\Microsoft\Windows\CurrentVersion\Run"
APP_NAME = "MycroftAssistant"


def _command() -> str:
    """pythonw.exe starts the app without a black console window."""
    if getattr(sys, "frozen", False):            # running as Mycroft.exe
        return f'"{sys.executable}"'
    python = Path(sys.executable)
    pythonw = python.with_name("pythonw.exe")
    exe = pythonw if pythonw.exists() else python
    main = Path(__file__).resolve().parents[2] / "main.py"
    return f'"{exe}" "{main}"'


def is_enabled() -> bool:
    try:
        with winreg.OpenKey(winreg.HKEY_CURRENT_USER, RUN_KEY, 0, winreg.KEY_READ) as key:
            winreg.QueryValueEx(key, APP_NAME)
        return True
    except Exception:
        return False


_ON = {"on": True, "enable": True, "yes": True, "true": True, "start": True}


@tool(
    description="Turns 'start automatically when Windows starts' on or off for this assistant.",
    args='{"state": "on"}',
    triggers=("startup", "start up", "autostart", "auto start", "windows start", "boot", "log in", "login"),
    patterns=[
        (r"^(?:please\s+)?(?:turn|switch)\s+(on|off)\s+(?:auto\s*start|start\s*up|startup)(?:\s+(?:for\s+you|with\s+windows))?$",
         lambda m: {"state": m.group(1)}),
        (r"^(?:please\s+)?(enable|disable)\s+(?:auto\s*start|start\s*up|startup|start\s+with\s+windows|run\s+at\s+startup)$",
         lambda m: {"state": "on" if m.group(1).lower() == "enable" else "off"}),
        (r"^(?:please\s+)?start\s+(?:automatically\s+)?(?:with|when)\s+windows(?:\s+starts)?$",
         lambda m: {"state": "on"}),
        (r"^(?:please\s+)?(?:launch|run)\s+(?:yourself\s+)?(?:at|on)\s+(?:startup|boot|login)$",
         lambda m: {"state": "on"}),
        (r"^(?:please\s+)?(?:don't|do\s+not|stop)\s+start(?:ing)?\s+(?:automatically\s+)?(?:with|when)\s+windows(?:\s+starts)?$",
         lambda m: {"state": "off"}),
    ],
)
def set_autostart(state: str = "on") -> str:
    if winreg is None:
        return "Auto start only works on Windows."
    turn_on = str(state).strip().lower() in _ON
    try:
        with winreg.OpenKey(winreg.HKEY_CURRENT_USER, RUN_KEY, 0, winreg.KEY_SET_VALUE) as key:
            if turn_on:
                winreg.SetValueEx(key, APP_NAME, 0, winreg.REG_SZ, _command())
            else:
                try:
                    winreg.DeleteValue(key, APP_NAME)
                except FileNotFoundError:
                    return "I was not set to start with Windows."
    except Exception as e:
        return f"I couldn't change the startup setting: {e}"
    return ("I will now start automatically when Windows starts." if turn_on
            else "I will no longer start automatically.")