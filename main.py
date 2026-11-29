import sys
import threading

from PySide6.QtGui import QFont
from PySide6.QtWidgets import QApplication

from core.tools import _load_installed_apps, start_file_index
from core.voice import get_model
from gui.main_window import MainWindow

# Load the slow things in the background so the first command is fast
threading.Thread(target=_load_installed_apps, daemon=True).start()
threading.Thread(target=get_model, daemon=True).start()
start_file_index()

app = QApplication(sys.argv)
app.setStyle("Fusion")
app.setFont(QFont("Segoe UI", 10))
window = MainWindow()
window.show()
sys.exit(app.exec())