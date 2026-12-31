"""Checks all gestures live with fake actions, and records hand points for tuning.

Usage: uv run python scripts/record_points.py

Saves only hand-point numbers, in the recordings folder, which Git ignores. Never pictures.
"""

import argparse
import json
import time
from collections import Counter, deque
from collections.abc import Callable
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
from typing import Any

from PySide6.QtWidgets import QApplication

from guided import Guide, Step
from wavecontrol.actions import (
    Action,
    ActionLog,
    ActionPerformer,
    Command,
    RecordingPerformer,
)
from wavecontrol.camera import Image, Webcam
from wavecontrol.control import Controller
from wavecontrol.engine import Engine, Result
from wavecontrol.tracking import Hand, MediaPipeTracker
from wavecontrol.ui.main_window import MainWindow

FOLDER = Path(__file__).resolve().parents[1] / "recordings"
GET_READY = 5.0
INTRO = (
    "Nothing on your computer will change: actions are only written down. Hand points (numbers, "
    "no pictures) are kept on this laptop. Use one hand. Click Start."
)
STEPS = (
    Step("swipe_right", "SWIPE RIGHT 5 times: open hand, then lower it each time", 16),
    Step("swipe_left", "SWIPE LEFT 5 times: open hand, then lower it each time", 16),
    Step("open_palm", "Hold an OPEN PALM still until this step ends", 4),
    Step("pinch_up", "Keep thumb and index finger PINCHED together, and move slowly UP", 5),
    Step("pinch_down", "Keep thumb and index finger PINCHED together, and move slowly DOWN", 5),
    Step("point", "POINT upwards with your index finger. Move the red dot around", 6),
    Step("waving", "WAVE hello", 6),
    Step("talking", "Talk with your hands, as if explaining something", 8),
    Step("fist_off", "Hold a FIST until the text above says gestures are off", 4),
    Step("fist_on", "Relax your hand, then hold a FIST again until they are back on", 6),
)


class ComparingTracker:
    """Can run several settings on the same pictures, which is slower. The app uses the first."""

    def __init__(self, compare: bool) -> None:
        self._trackers = {
            "normal": MediaPipeTracker(),
        }
        if compare:
            self._trackers["sensitive"] = MediaPipeTracker(find=0.3, present=0.3, follow=0.3)
            self._trackers["search"] = MediaPipeTracker(find=0.3, present=0.3, search_always=True)
        self._pool = ThreadPoolExecutor(len(self._trackers))
        # Only the last few pictures, to match them with the engine's results.
        self.recent: deque[tuple[Image, dict[str, tuple[Hand, ...]]]] = deque(maxlen=6)

    def find_hands(self, picture: Image, milliseconds: int) -> tuple[Hand, ...]:
        jobs = {
            name: self._pool.submit(tracker.find_hands, picture, milliseconds)
            for name, tracker in self._trackers.items()
        }
        found = {name: job.result() for name, job in jobs.items()}
        self.recent.append((picture, found))
        return found["normal"]

    def all_for(self, result: Result) -> dict[str, tuple[Hand, ...]]:
        same = (found for picture, found in tuple(self.recent) if picture is result.picture)
        return next(same, {"normal": result.hands})

    def close(self) -> None:
        self._pool.shutdown()
        self.recent.clear()
        for tracker in self._trackers.values():
            tracker.close()


class Tee:
    """Shows actions in the window and also counts them. Both are fake."""

    def __init__(self, *performers: ActionPerformer) -> None:
        self._performers = performers

    def perform(self, command: Command) -> None:
        for performer in self._performers:
            performer.perform(command)


def summary(commands: list[Command]) -> str:
    counts = Counter(c.action for c in commands if c.action not in (Action.VOLUME, Action.POINTER))
    parts = [f"{action} x{count}" for action, count in counts.items()]
    volume = sum(c.change for c in commands)
    if volume:
        parts.append(f"volume {volume:+.0%}")
    dots = sum(c.position is not None for c in commands)
    if dots:
        parts.append(f"laser in {dots} pictures")
    return ", ".join(parts) or "nothing"


def as_numbers(hands: tuple[Hand, ...]) -> list[dict[str, object]]:
    return [
        {
            "side": hand.side,
            "confidence": round(hand.side_confidence, 3),
            "points": [[round(v, 5) for v in (p.x, p.y, p.z)] for p in hand.points],
        }
        for hand in hands
    ]


Frame = dict[str, Any]


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--only", nargs="+", choices=[step.name for step in STEPS])
    parser.add_argument("--compare", action="store_true", help="also try other tracker settings")
    options = parser.parse_args()
    chosen = [s for s in STEPS if options.only is None or s.name in options.only]
    app = QApplication([])
    practice, fake = ActionLog(), RecordingPerformer()
    trackers: list[ComparingTracker] = []

    def make_tracker() -> ComparingTracker:
        trackers.append(ComparingTracker(options.compare))
        return trackers[-1]

    engine = Engine(Webcam, make_tracker, Controller(Tee(practice, fake)))
    guide = Guide(app, MainWindow(engine, practice), engine, INTRO)
    problem = guide.start()
    if problem:
        print(f"Stopped: {problem}")
        return 1

    first = engine.latest
    start = first.captured_at if first else 0.0
    height, width = first.picture.shape[:2] if first else (480, 640)
    steps: dict[str, list[Frame]] = {}
    switches: list[bool] = []

    def saver(name: str) -> Callable[[Result], None]:
        frames = steps.setdefault(name, [])

        def save(result: Result) -> None:
            if result.status.switched:
                switches.append(result.status.enabled)
            found = trackers[-1].all_for(result)
            frame: Frame = {name: as_numbers(hands) for name, hands in found.items()}
            frame["hands"] = frame.pop("normal")
            frame["time"] = round(result.captured_at - start, 4)
            frame["brightness"] = round(result.brightness)
            frame["delay"] = round(result.delay, 4)
            frames.append(frame)

        return save

    for step in chosen:
        waiting = len(fake.commands)
        guide.count_down(step, GET_READY, saver(f"{step.name} (before)"))
        before = len(fake.commands)
        guide.run(step, saver(step.name))
        frames = steps[step.name]
        count = max(1, len(frames))
        found = ", ".join(
            f"{name} {sum(bool(f.get(key)) for f in frames) / count:.0%}"
            for name, key in (("normal", "hands"), ("sensitive", "sensitive"), ("search", "search"))
            if frames and key in frames[0]
        )
        light = sum(f["brightness"] for f in frames) / count
        print(
            f"{step.name:12} {count / step.seconds:3.0f} fps, light {light:3.0f}, hand in {found}"
        )
        print(f"             did: {summary(fake.commands[before:])}", end="")
        print(f"   (before: {summary(fake.commands[waiting:before])})", flush=True)

    enabled = engine.latest.status.enabled if engine.latest else None
    turns = ", ".join("on" if on else "off" for on in switches) or "never"
    print(f"fist switched gestures: {turns}. On at the end: {enabled}")
    complete = guide.finish()
    if not complete:
        print("Not saved: the test did not finish.")
        return 1
    FOLDER.mkdir(exist_ok=True)
    path = FOLDER / time.strftime("%Y%m%d-%H%M%S.landmarks.json")
    path.write_text(json.dumps({"width": width, "height": height, "steps": steps}))
    print(f"Saved numbers only: {path.name} ({path.stat().st_size / 1e6:.1f} MB)")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
