import sys
sys.coinit_flags = 2   # COM mode STA: must be set BEFORE pywinauto / comtypes / Qt are imported
import threading

import os
import traceback
from pathlib import Path

# A windowed .exe has no console, so these are None and some libraries crash on that
if sys.stdout is None:
    sys.stdout = open(os.devnull, "w")
if sys.stderr is None:
    sys.stderr = open(os.devnull, "w")

# Every crash is written to a file, because there is no console to read it from
ERROR_LOG = Path.home() / ".ai_assistant" / "error.log"


def _log_error(exc_type, exc, tb):
    ERROR_LOG.parent.mkdir(parents=True, exist_ok=True)
    with open(ERROR_LOG, "a", encoding="utf-8") as f:
        f.write("".join(traceback.format_exception(exc_type, exc, tb)) + "\n")


sys.excepthook = _log_error
threading.excepthook = lambda a: _log_error(a.exc_type, a.exc_value, a.exc_traceback)

from PySide6.QtGui import QFont
from PySide6.QtWidgets import QApplication

from core.tools import _load_installed_apps, start_file_index
from core.voice import get_model
from gui.shell import AppShell
from gui.styles import STYLE
from core.agent import warm_up

# Load the slow things in the background so the first command is fast
threading.Thread(target=_load_installed_apps, daemon=True).start()
threading.Thread(target=get_model, daemon=True).start()
start_file_index()

threading.Thread(target=warm_up, daemon=True).start()

app = QApplication(sys.argv)
app.setStyle("Fusion")
app.setFont(QFont("Segoe UI", 10))
app.setStyleSheet(STYLE)
app.setQuitOnLastWindowClosed(False)    # closing the full window must not close the app

# Run "python main.py --full" to open the full window at start (handy while developing)
shell = AppShell(app, open_full="--full" in sys.argv)
sys.exit(app.exec())