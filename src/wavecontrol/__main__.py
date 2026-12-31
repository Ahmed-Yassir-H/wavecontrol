"""Starts the app: python -m wavecontrol"""

import sys

from PySide6.QtWidgets import QApplication

from wavecontrol.ui.main_window import MainWindow


def main() -> int:
    app = QApplication(sys.argv)
    window = MainWindow()
    window.show()
    return app.exec()


if __name__ == "__main__":
    raise SystemExit(main())
