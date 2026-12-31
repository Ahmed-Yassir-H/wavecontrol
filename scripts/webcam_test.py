"""A guided test with the real webcam. Usage: uv run python scripts/webcam_test.py

Shows the normal app window with instructions, and prints only numbers at the end.
No picture and no hand point is saved.
"""

import argparse
import json
import time
from collections import Counter
from collections.abc import Callable
from dataclasses import dataclass, field
from statistics import median, quantiles

from PySide6.QtCore import Qt
from PySide6.QtWidgets import QApplication, QLabel, QPushButton

from wavecontrol.camera import Camera, Image, Webcam
from wavecontrol.engine import Engine, Result
from wavecontrol.tracking import MediaPipeTracker
from wavecontrol.ui.main_window import MainWindow

STEPS = {
    "no hand": "Keep your hands out of view",
    "right hand": "Hold up your RIGHT hand, palm to the camera",
    "left hand": "Hold up your LEFT hand, palm to the camera",
    "moving": "Move your RIGHT hand slowly around the picture",
    "both hands": "Hold up BOTH hands",
}
SECONDS_TO_GET_READY = 6.0


class CountingCamera:
    """The real webcam, plus a count of the pictures it gave."""

    def __init__(self) -> None:
        self._webcam: Camera = Webcam()
        self.pictures = 0

    def read(self) -> Image | None:
        picture = self._webcam.read()
        self.pictures += picture is not None
        return picture

    def release(self) -> None:
        self._webcam.release()


@dataclass
class Step:
    """Only numbers are kept, never the pictures they came from."""

    seconds: float = 0
    camera_pictures: int = 0
    delays: list[float] = field(default_factory=list)
    brightness: list[float] = field(default_factory=list)
    hands: Counter[int] = field(default_factory=Counter)
    sides: Counter[str] = field(default_factory=Counter)

    def add(self, result: Result) -> None:
        self.delays.append(result.delay * 1000)
        self.brightness.append(result.brightness)
        self.hands[len(result.hands)] += 1
        self.sides.update(hand.side for hand in result.hands)

    def summary(self) -> dict[str, object]:
        count = len(self.delays)
        if count < 2:
            return {"processed": count}
        return {
            "processed": count,
            "camera_fps": round(self.camera_pictures / self.seconds, 1),
            "processed_fps": round(count / self.seconds, 1),
            "delay_ms_median": round(median(self.delays), 1),
            "delay_ms_95_percent": round(quantiles(self.delays, n=20)[-1], 1),
            "delay_ms_worst": round(max(self.delays), 1),
            "brightness": round(median(self.brightness)),
            "hands_seen": {str(n): f"{self.hands[n] / count:.0%}" for n in sorted(self.hands)},
            "sides": dict(self.sides),
        }


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--seconds", type=float, default=5, help="measured time per step")
    options = parser.parse_args()

    app = QApplication([])
    cameras: list[CountingCamera] = []

    def open_camera() -> Camera:
        cameras.append(CountingCamera())
        return cameras[-1]

    engine = Engine(open_camera, MediaPipeTracker)
    window = MainWindow(engine)
    window.setWindowFlag(Qt.WindowType.WindowStaysOnTopHint)
    instruction = QLabel("Click Start when you are ready. Then follow the text here.")
    instruction.setAlignment(Qt.AlignmentFlag.AlignCenter)
    instruction.setStyleSheet("font-size: 26px; font-weight: 600; padding: 12px;")
    instruction.setWordWrap(True)
    start = QPushButton("Start")
    start.setMinimumHeight(64)
    start.setStyleSheet("font-size: 26px; font-weight: 600;")
    clicked: list[bool] = []
    start.clicked.connect(lambda: clicked.append(True))
    page = window.centralWidget()
    layout = page.layout() if page else None
    if layout is not None:
        layout.addWidget(instruction)
        layout.addWidget(start)
    window.button.hide()  # Start does the same job here.
    window.show()
    window.raise_()
    window.activateWindow()

    def run_until(done: Callable[[], bool], each_time: Callable[[], None] = lambda: None) -> None:
        while not done() and window.isVisible():
            app.processEvents()
            each_time()
            time.sleep(0.002)

    report: dict[str, object] = {}
    run_until(lambda: bool(clicked))
    if not clicked:
        print("Stopped: the window was closed before the test began. The camera stayed off.")
        return 1
    start.hide()
    instruction.setText("Starting the camera...")
    started = time.perf_counter()
    window.button.click()
    run_until(lambda: engine.latest is not None or engine.error is not None)
    if engine.latest is None:
        print(f"Stopped: {engine.error or 'the window was closed'}")
        engine.stop()
        return 1
    report["seconds_to_first_picture"] = round(time.perf_counter() - started, 1)
    height, width = engine.latest.picture.shape[:2]
    report["picture_size"] = f"{width}x{height}"

    for name, text in STEPS.items():
        ready = time.monotonic() + SECONDS_TO_GET_READY

        def count_down(text: str = text, end: float = ready) -> None:
            instruction.setText(f"Get ready ({end - time.monotonic():.0f}): {text}")

        run_until(lambda end=ready: time.monotonic() > end, count_down)  # type: ignore[misc]
        instruction.setText(f"MEASURING, hold it: {text}")
        step = Step()
        first_count, begin = cameras[-1].pictures, time.perf_counter()

        seen: list[float] = []

        def collect(step: Step = step, seen: list[float] = seen) -> None:
            newest = engine.latest
            if newest is not None and newest.captured_at not in seen[-1:]:
                seen.append(newest.captured_at)
                step.add(newest)

        finish = time.monotonic() + options.seconds
        run_until(lambda end=finish: time.monotonic() > end, collect)  # type: ignore[misc]
        step.seconds = time.perf_counter() - begin
        step.camera_pictures = cameras[-1].pictures - first_count
        report[name] = step.summary()

    closed_early = not window.isVisible()
    instruction.setText("Finished. Thank you! Is the camera light off?")
    app.processEvents()
    released = engine.stop()
    finished = time.monotonic()
    run_until(lambda: time.monotonic() > finished + 3)
    window.close()
    report["released"] = released
    report["closed_early"] = closed_early
    print(json.dumps(report, indent=2))
    return 0 if released and not closed_early else 1


if __name__ == "__main__":
    raise SystemExit(main())
