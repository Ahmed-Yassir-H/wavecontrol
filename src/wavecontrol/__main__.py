"""Starts the app: python -m wavecontrol"""

import sys

from PySide6.QtWidgets import QApplication, QSystemTrayIcon

from wavecontrol.actions import ActionLog
from wavecontrol.camera import Webcam
from wavecontrol.control import Controller
from wavecontrol.desktop import ActionRunner, DesktopActions
from wavecontrol.engine import Engine
from wavecontrol.tracking import MediaPipeTracker
from wavecontrol.ui.background import Background
from wavecontrol.ui.main_window import MainWindow
from wavecontrol.windows import HOTKEY_NAME, EmergencyShortcut, WindowsSystem


def main() -> int:
    app = QApplication(sys.argv)
    # Hiding the window must not end the app. Closing it does: see below.
    app.setQuitOnLastWindowClosed(False)

    action_log = ActionLog()
    runner = ActionRunner(lambda: DesktopActions(WindowsSystem()), action_log.report)
    # The camera stays off until the user turns it on.
    engine = Engine(Webcam, MediaPipeTracker, Controller(runner))

    def stop_everything() -> None:
        engine.request_stop()
        runner.forget()

    shortcut = EmergencyShortcut(stop_everything)
    window = MainWindow(engine, action_log, runner)
    window.shortcut.setText(
        f"Emergency stop from any app: {HOTKEY_NAME}"
        if shortcut.works
        else f"Another program already uses {HOTKEY_NAME}, so the emergency stop does not work."
    )
    background = Background(engine, action_log)

    def open_window() -> None:
        window.showNormal()
        window.raise_()
        window.activateWindow()

    background.open_window.connect(open_window)
    background.quit_app.connect(window.close)
    window.background.clicked.connect(window.hide)
    # Without a tray icon there would be no way back to a hidden window.
    window.background.setEnabled(QSystemTrayIcon.isSystemTrayAvailable())
    window.closed.connect(app.quit)

    window.show()
    background.start()
    try:
        return app.exec()
    finally:
        engine.stop()
        background.close()
        shortcut.close()
        runner.close()


if __name__ == "__main__":
    raise SystemExit(main())
