"""A guided test with the real webcam. Usage: uv run python scripts/webcam_test.py

Shows the normal app window with instructions, and prints only numbers at the end.
No picture and no hand point is saved.
"""

import argparse
import json
from collections import Counter
from dataclasses import dataclass, field
from statistics import median, quantiles

from PySide6.QtWidgets import QApplication

from guided import Guide, Step
from wavecontrol.actions import PracticeLog
from wavecontrol.camera import Camera, Image, Webcam
from wavecontrol.control import Controller
from wavecontrol.engine import Engine, Result
from wavecontrol.tracking import MediaPipeTracker
from wavecontrol.ui.main_window import MainWindow

STEPS = (
    ("no hand", "Keep your hands out of view"),
    ("right hand", "Hold up your RIGHT hand, palm to the camera"),
    ("left hand", "Hold up only your LEFT hand, palm to the camera"),
    ("moving", "Move only your RIGHT hand slowly around the picture"),
    ("both hands", "Hold up BOTH hands"),
)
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
class Measured:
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
    practice = PracticeLog()
    cameras: list[CountingCamera] = []

    def open_camera() -> Camera:
        cameras.append(CountingCamera())
        return cameras[-1]

    engine = Engine(open_camera, MediaPipeTracker, Controller(practice))
    guide = Guide(
        app, MainWindow(engine, practice), engine, "Click Start, then follow the text here."
    )
    problem = guide.start()
    if problem:
        print(f"Stopped: {problem}")
        return 1
    report: dict[str, object] = {}
    if engine.latest is not None:
        height, width = engine.latest.picture.shape[:2]
        report["picture_size"] = f"{width}x{height}"

    for name, text in STEPS:
        measured = Measured()
        before = 0

        def add(result: Result, to: Measured = measured) -> None:
            if not to.delays:
                nonlocal before
                before = cameras[-1].pictures
            to.add(result)

        step = Step(name, text, options.seconds)
        guide.count_down(step, SECONDS_TO_GET_READY)
        measured.seconds = guide.run(step, add)
        measured.camera_pictures = cameras[-1].pictures - before
        report[name] = measured.summary()

    report["went_to_plan"] = guide.finish()
    print(json.dumps(report, indent=2))
    return 0 if report["went_to_plan"] else 1


if __name__ == "__main__":
    raise SystemExit(main())
