"""Shows the app window with big instructions, for tests that need a person."""

import time
from collections.abc import Callable
from dataclasses import dataclass

from PySide6.QtCore import Qt
from PySide6.QtWidgets import QApplication, QLabel, QPushButton

from wavecontrol.engine import Engine, Result
from wavecontrol.ui.main_window import MainWindow


@dataclass(frozen=True)
class Step:
    name: str
    text: str
    seconds: float


class Guide:
    """The camera stays off until the person clicks Start, and is released at the end."""

    def __init__(self, app: QApplication, window: MainWindow, engine: Engine, intro: str) -> None:
        self._app = app
        self._window = window
        self._engine = engine
        self._clicked = False
        self._text = QLabel(intro)
        self._text.setAlignment(Qt.AlignmentFlag.AlignCenter)
        self._text.setWordWrap(True)
        self._text.setStyleSheet("font-size: 24px; font-weight: 600; padding: 12px;")
        self._start = QPushButton("Start")
        self._start.setMinimumHeight(64)
        self._start.setStyleSheet("font-size: 26px; font-weight: 600;")
        self._start.clicked.connect(self._on_start)
        page = window.centralWidget()
        layout = page.layout() if page else None
        if layout is not None:
            layout.addWidget(self._text)
            layout.addWidget(self._start)
        window.button.hide()  # Start does the same job here.
        window.setWindowFlag(Qt.WindowType.WindowStaysOnTopHint)
        window.show()
        window.raise_()
        window.activateWindow()

    def _on_start(self) -> None:
        self._clicked = True

    @property
    def closed(self) -> bool:
        return not self._window.isVisible()

    def _run_until(self, done: Callable[[], bool], each: Callable[[], None] | None = None) -> None:
        while not done() and not self.closed:
            self._app.processEvents()
            if each:
                each()
            time.sleep(0.002)

    def start(self) -> str | None:
        """Wait for Start, then for the first picture. Returns a problem, or None if all is well."""
        self._run_until(lambda: self._clicked)
        if not self._clicked:
            return "The window was closed before the test began. The camera stayed off."
        self._start.hide()
        self._text.setText("Starting the camera...")
        self._engine.start()
        self._run_until(lambda: self._engine.latest is not None or self._engine.error is not None)
        if self._engine.latest is None:
            self._engine.stop()
            return self._engine.error or "The window was closed."
        return None

    def count_down(
        self, step: Step, seconds: float, on_result: Callable[[Result], None] | None = None
    ) -> None:
        self._show(f"Get ready, {step.text}", seconds, on_result)

    def run(self, step: Step, on_result: Callable[[Result], None]) -> float:
        """Pass on every new result for the length of the step. Returns the seconds measured."""
        return self._show(f"NOW: {step.text}", step.seconds, on_result)

    def _show(self, text: str, seconds: float, on_result: Callable[[Result], None] | None) -> float:
        begin = time.monotonic()
        seen = [0.0]

        def pass_on() -> None:
            self._text.setText(f"{text}  ({max(0, seconds - time.monotonic() + begin):.0f})")
            newest = self._engine.latest
            if on_result and newest is not None and newest.captured_at != seen[0]:
                seen[0] = newest.captured_at
                on_result(newest)

        self._run_until(lambda: time.monotonic() > begin + seconds, pass_on)
        return time.monotonic() - begin

    def finish(self) -> bool:
        """Release the camera and close. True if everything went to plan."""
        closed_early = self.closed
        self._text.setText("Finished. Thank you! The camera is off.")
        released = self._engine.stop()
        end = time.monotonic() + 2
        self._run_until(lambda: time.monotonic() > end)
        self._window.close()
        return released and not closed_early
