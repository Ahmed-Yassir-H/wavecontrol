"""The main window: camera status, live preview and one button."""

from PySide6.QtCore import QTimer
from PySide6.QtGui import QCloseEvent
from PySide6.QtWidgets import QHBoxLayout, QLabel, QMainWindow, QPushButton, QVBoxLayout, QWidget

from wavecontrol.engine import Engine, Result, SpeedMeter, State
from wavecontrol.ui.preview import Preview

STATUS = {
    State.OFF: "Camera off",
    State.STARTING: "Camera starting...",
    State.ON: "Camera on",
    State.STOPPING: "Camera turning off...",
}
DARK = "It is quite dark. Turn on a light, or face a window, so your hand is easier to see."
STATUS_STYLE = "font-weight: 600; padding: 4px 12px; border-radius: 12px; "


class MainWindow(QMainWindow):
    def __init__(self, engine: Engine) -> None:
        super().__init__()
        self._engine = engine
        self._meter = SpeedMeter()
        self._last: Result | None = None
        self._shown_state: State | None = None
        self.setWindowTitle("WaveControl")
        self.resize(760, 640)

        self.camera_status = QLabel()
        self.camera_status.setAccessibleName("Camera status")
        self.button = QPushButton()
        self.button.setMinimumHeight(36)
        self.button.clicked.connect(self._switch_camera)
        self.preview = Preview()
        self.details = QLabel("Pictures stay in memory. Nothing is saved or sent.")
        self.details.setWordWrap(True)

        top = QHBoxLayout()
        top.addWidget(self.camera_status)
        top.addStretch()
        top.addWidget(self.button)
        layout = QVBoxLayout()
        layout.addLayout(top)
        layout.addWidget(self.preview, stretch=1)
        layout.addWidget(self.details)
        page = QWidget()
        page.setLayout(layout)
        self.setCentralWidget(page)

        # The window asks for the newest result. A slow window can never build up a queue.
        self._timer = QTimer(self)
        self._timer.timeout.connect(self.refresh)
        self._timer.start(15)
        self.refresh()

    def _switch_camera(self) -> None:
        if self._engine.state is State.OFF:
            self._meter = SpeedMeter()
            self._last = None
            self._engine.start()
        else:
            self._engine.request_stop()
        self.refresh()

    def refresh(self) -> None:
        state = self._engine.state
        if state is not self._shown_state:
            self._show_state(state)
        result = self._engine.latest
        if state is State.ON and result is not None:
            if result is not self._last:
                self._last = result
                self._meter.add(result)
                self.preview.show_result(result)
                self.details.setText(self._describe(result))
        else:
            self._last = None
            self.preview.show_message(self._engine.error or STATUS[state])

    def _show_state(self, state: State) -> None:
        self._shown_state = state
        self.camera_status.setText(STATUS[state])
        colours = (
            "background: #2E3338; color: white;"
            if state is State.OFF
            else "background: #B42318; color: white;"
        )
        self.camera_status.setStyleSheet(STATUS_STYLE + colours)
        self.button.setText("Turn camera on" if state is State.OFF else "Turn camera off")
        self.button.setEnabled(state is not State.STOPPING)
        if state is State.OFF:
            self.details.setText("Pictures stay in memory. Nothing is saved or sent.")

    def _describe(self, result: Result) -> str:
        count = len(result.hands)
        parts = [{0: "No hand in view", 1: "1 hand"}.get(count, f"{count} hands")]
        speed = self._meter.speed()
        if speed:
            parts.append(f"{speed.frames_per_second:.0f} pictures per second")
            parts.append(f"{speed.delay * 1000:.0f} ms delay")
        text = "  |  ".join(parts)
        return f"{text}\n{DARK}" if result.is_dark else text

    def closeEvent(self, event: QCloseEvent) -> None:
        """Closing the window always releases the camera."""
        self._timer.stop()
        self._engine.stop()
        event.accept()
