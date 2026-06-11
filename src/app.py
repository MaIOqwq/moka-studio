"""
Moka Studio GUI — PySide6 + QFluentWidgets
Multi-engine AI voice synthesis workstation.
"""
import sys
import os

# Ensure src/ is on path for imports
SRC_DIR = os.path.dirname(os.path.abspath(__file__))
if SRC_DIR not in sys.path:
    sys.path.insert(0, SRC_DIR)

from PySide6.QtWidgets import QApplication
from PySide6.QtCore import Qt
from PySide6.QtGui import QIcon

from ui.main_window import MainWindow
from config import ASSETS_DIR


def main():
    app = QApplication(sys.argv)
    app.setApplicationName("Moka Studio")

    # App icon — taskbar, title bar, alt-tab
    icon_path = os.path.join(ASSETS_DIR, "icons", "app.ico")
    if os.path.exists(icon_path):
        app.setWindowIcon(QIcon(icon_path))
        app.setApplicationDisplayName("Moka Studio")

    # Enable high-DPI rendering
    app.setStyle("Fusion")  # consistent cross-platform base

    win = MainWindow()
    win.show()

    sys.exit(app.exec())


if __name__ == "__main__":
    main()
