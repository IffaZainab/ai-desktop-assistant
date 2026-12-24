import sys
import threading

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