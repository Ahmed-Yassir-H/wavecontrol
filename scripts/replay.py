"""Plays recorded hand points through the gesture rules, with fake actions.

Usage: uv run python scripts/replay.py [recording] [hands|sensitive|search]
"""

import json
import sys
from collections import Counter
from pathlib import Path

from wavecontrol.actions import Action, RecordingPerformer
from wavecontrol.control import Controller, Mode
from wavecontrol.tracking import Hand, Point

FOLDER = Path(__file__).resolve().parents[1] / "recordings"


def main() -> int:
    recordings = sorted(FOLDER.glob("*.landmarks.json"))
    path = Path(sys.argv[1]) if len(sys.argv) > 1 else recordings[-1]
    tracker = sys.argv[2] if len(sys.argv) > 2 else "hands"
    data = json.loads(path.read_text())
    aspect = data["width"] / data["height"]
    print(path.name)
    for name, frames in data["steps"].items():
        fake = RecordingPerformer()
        controller = Controller(fake, Mode.SLIDES)
        shapes: Counter[str] = Counter()
        events: list[str] = []
        for frame in frames:
            hands = tuple(
                Hand(tuple(Point(*p) for p in hand["points"]), hand["side"], hand["confidence"])
                for hand in frame[tracker]
            )
            status = controller.update(frame["time"], hands, aspect)
            shapes[str(status.gesture or "-")] += 1
            moment = frame["time"] - frames[0]["time"]
            if status.fired and status.fired.action is not Action.VOLUME:
                events.append(f"{status.fired.action}@{moment:.1f}s")
            if status.switched:
                events.append(f"gestures {'on' if status.enabled else 'off'}@{moment:.1f}s")
        volume = sum(command.change for command in fake.commands)
        laser = sum(command.position is not None for command in fake.commands)
        print(f"\n{name}: {' '.join(events) or 'nothing fired'}")
        print(f"   volume {volume:+.0%}, laser in {laser} pictures, seen as {dict(shapes)}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
