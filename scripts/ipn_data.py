"""Reads the IPN HandS files and keeps training and test people in separate files.

The format is described by the authors:
https://github.com/GibranBenitez/IPN-hand/blob/master/README_HandS.md
"""

import json
import zipfile
from collections.abc import Iterator
from dataclasses import dataclass
from pathlib import Path, PurePosixPath
from typing import Any, Literal

import numpy as np
from numpy.typing import NDArray

from wavecontrol.tracking import POINTS_PER_HAND, Hand, Point

FOLDER = Path(__file__).resolve().parents[1] / "data" / "ipn_hands"
ANNOTATIONS, LANDMARKS = "IPN_HandS_annotations.zip", "IPN_HandS_landmarks_MPHands.zip"
FPS = 30
ASPECT = 640 / 480
NOTHING, POINTING, THROW_LEFT, THROW_RIGHT = 0, 1, 7, 8
Split = Literal["train", "test"]


@dataclass(frozen=True)
class Segment:
    gesture: int
    start: float  # Seconds from the start of the video.
    end: float


@dataclass(frozen=True)
class Video:
    name: str
    segments: tuple[Segment, ...]
    count: NDArray[np.int8]  # Hands in each picture: 0, 1 or 2.
    is_right: NDArray[np.bool_]  # Picture, hand.
    points: NDArray[np.float32]  # Picture, hand, point, and x, y or z.

    @property
    def person(self) -> str:
        """Every person made four videos. The name starts with the group and the person."""
        return "_".join(self.name.split("_")[:2])

    @property
    def seconds(self) -> float:
        return len(self.count) / FPS

    def pictures(self) -> Iterator[tuple[float, tuple[Hand, ...]]]:
        for number, count in enumerate(self.count):
            hands = tuple(
                Hand(
                    tuple(Point(*map(float, p)) for p in self.points[number, hand]),
                    "right" if self.is_right[number, hand] else "left",
                    1.0,  # The files do not say how sure the model was.
                )
                for hand in range(count)
            )
            yield number / FPS, hands


def read_video(name: str, landmarks: dict[str, Any], annotation: str) -> Video:
    size = len(landmarks)
    count = np.zeros(size, np.int8)
    is_right = np.zeros((size, 2), np.bool_)
    points = np.zeros((size, 2, POINTS_PER_HAND, 3), np.float32)
    for key, picture in landmarks.items():
        # The authors count from 1. No picture may be missing or appear twice.
        number = int(PurePosixPath(key).stem.rsplit("_", 1)[1]) - 1
        hands = picture["hand_landmarks"] or []
        count[number] = len(hands)
        for index, hand in enumerate(hands):
            is_right[number, index] = hand["handedness"] == "Right"
            points[number, index] = [hand["landmarks"][str(n)] for n in range(POINTS_PER_HAND)]
    points[..., 0] = 1 - points[..., 0]  # Mirrored, like the preview in the app.

    segments = []
    for line in annotation.split("\n"):
        if line.strip():
            gesture, first, last = (int(part) for part in line.split(","))
            segments.append(Segment(gesture, (first - 1) / FPS, last / FPS))
    if not segments or abs(segments[-1].end - size / FPS) > 1:
        raise ValueError(f"{name}: the points and the labels do not belong together")
    return Video(name, tuple(segments), count, is_right, points)


def is_complete(folder: Path = FOLDER) -> bool:
    """The download script only keeps files that match the authors' fingerprints."""
    return all((folder / name).exists() for name in (ANNOTATIONS, LANDMARKS))


def read_split(split: Split, folder: Path = FOLDER) -> list[Video]:
    """Reads only the people of this split. The others are not even opened."""
    with (
        zipfile.ZipFile(folder / ANNOTATIONS) as labels,
        zipfile.ZipFile(folder / LANDMARKS) as landmarks,
    ):

        def find(archive: zipfile.ZipFile, name: str) -> str:
            found = [n for n in archive.namelist() if PurePosixPath(n).name == name]
            if len(found) != 1:
                raise FileNotFoundError(f"{name} was found {len(found)} times")
            return archive.read(found[0]).decode("utf-8")

        lists = {
            which: [PurePosixPath(line.split()[0]).stem for line in text.splitlines() if line]
            for which in ("train", "test")
            if (text := find(labels, f"{which}_list.txt"))
        }
        people = {
            which: {"_".join(name.split("_")[:2]) for name in names}
            for which, names in lists.items()
        }
        if people["train"] & people["test"]:
            raise ValueError("somebody is in both the training and the test list")
        return [
            read_video(
                name,
                json.loads(find(landmarks, f"{name}.json")),
                find(labels, f"{name}.txt"),
            )
            for name in sorted(lists[split])
        ]
