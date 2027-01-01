"""Cuts a few short clips from the training people of IPN HandS, for tests/test_real_hands.py.

Usage: uv run python scripts/make_test_clips.py

The clips hold hand points only. The throws were chosen because the app finds them, so they only
show that it still works after a change. They say nothing about how accurate it is.
The data is by Benitez-Garcia et al., licence CC BY 4.0.
"""

import json
from collections.abc import Sequence
from pathlib import Path
from typing import Any

import numpy as np

from evaluate import play
from ipn_data import FPS, NOTHING, THROW_LEFT, THROW_RIGHT, Segment, Video, is_complete, read_split
from wavecontrol.control import Limits

TARGET = Path(__file__).resolve().parents[1] / "tests" / "data" / "ipn_hands_clips.json"
EACH = 4
BEFORE, AFTER = 0.7, 0.7  # Seconds around a throw.
CALM_SECONDS = 3.0
FAST = 4.0  # Palm sizes per second. Calm clips should contain some fast movement.


def cut(video: Video, start: float, end: float) -> dict[str, Any]:
    first, last = max(0, round(start * FPS)), min(len(video.count), round(end * FPS))
    pictures = []
    for number in range(first, last):
        pictures.append(
            [
                {
                    "side": "right" if video.is_right[number, hand] else "left",
                    "points": np.round(video.points[number, hand, :, :2].astype(float), 4).tolist(),
                }
                for hand in range(video.count[number])
            ]
        )
    return {"video": video.name, "first_picture": first + 1, "pictures": pictures}


def events_of(clip: dict[str, Any], video: Video) -> list[str]:
    """What the app does when it sees only this clip."""
    first = clip["first_picture"] - 1
    part = slice(first, first + len(clip["pictures"]))
    alone = Video(video.name, (), video.count[part], video.is_right[part], video.points[part])
    return [name for _, name in play(alone, Limits())[0]]


def highest_speed(video: Video, start: float, end: float) -> float:
    part = slice(round(start * FPS), round(end * FPS))
    seen = video.count[part] > 0
    if seen.sum() < 0.9 * len(seen) or len(seen) < 10:
        return 0.0
    points = video.points[part, 0]
    size = np.median(np.abs(points[:, 9, 1] - points[:, 0, 1])) + 1e-6
    return float(np.abs(points[3:, 9, 0] - points[:-3, 9, 0]).max() * 4 / 3 / size / (3 / FPS))


def choose(videos: Sequence[Video], wanted: str) -> list[dict[str, Any]]:
    """At most one clip from each person."""
    clips: list[dict[str, Any]] = []
    people: set[str] = set()
    for video in videos:
        if len(clips) == EACH:
            break
        for segment in video.segments:
            span = span_of(segment, wanted)
            if video.person in people or span is None:
                continue
            if wanted == "nothing" and highest_speed(video, *span) < FAST:
                continue
            clip = cut(video, *span)
            expected = [] if wanted == "nothing" else [wanted]
            if events_of(clip, video) == expected:
                clips.append(clip | {"expected": expected})
                people.add(video.person)
    return clips


def span_of(segment: Segment, wanted: str) -> tuple[float, float] | None:
    throws = {"next_slide": THROW_RIGHT, "previous_slide": THROW_LEFT}
    if wanted in throws:
        if segment.gesture != throws[wanted]:
            return None
        return max(0.0, segment.start - BEFORE), segment.end + AFTER
    if segment.gesture != NOTHING or segment.end - segment.start < CALM_SECONDS + 1:
        return None
    return segment.start + 0.5, segment.start + 0.5 + CALM_SECONDS


def main() -> int:
    if not is_complete():
        print("The data is not here yet. Run: uv run python scripts/get_dataset.py")
        return 1
    videos = read_split("train")
    clips = [
        clip
        for wanted in ("next_slide", "previous_slide", "nothing")
        for clip in choose(videos, wanted)
    ]
    content = {
        "about": "Short clips from the training list of IPN HandS by Benitez-Garcia et al., "
        "CC BY 4.0, https://github.com/GibranBenitez/IPN-hand. Mirrored and rounded.",
        "width": 640,
        "height": 480,
        "pictures_per_second": FPS,
        "clips": clips,
    }
    TARGET.parent.mkdir(exist_ok=True)
    TARGET.write_text(json.dumps(content, separators=(",", ":")) + "\n", encoding="utf-8")
    print(f"{len(clips)} clips, {TARGET.stat().st_size} bytes")
    for clip in clips:
        print(f"  {clip['video']}: {len(clip['pictures'])} pictures, {clip['expected']}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
