"""Turns a picture into 21 points per hand. Only this file knows about MediaPipe."""

from dataclasses import dataclass
from typing import Literal, Protocol

import mediapipe as mp
from mediapipe.tasks.python import BaseOptions, vision

from wavecontrol.camera import Image
from wavecontrol.model import MODEL_PATH, is_genuine

POINTS_PER_HAND = 21

# Which points are joined by a line when a hand is drawn.
BONES: tuple[tuple[int, int], ...] = (
    *((0, 1), (1, 2), (2, 3), (3, 4)),  # thumb
    *((0, 5), (5, 6), (6, 7), (7, 8)),  # index finger
    *((5, 9), (9, 10), (10, 11), (11, 12)),  # middle finger
    *((9, 13), (13, 14), (14, 15), (15, 16)),  # ring finger
    *((13, 17), (17, 18), (18, 19), (19, 20), (0, 17)),  # little finger and palm
)


@dataclass(frozen=True)
class Point:
    """x and y run from 0 to 1 across the picture. A smaller z is closer to the camera."""

    x: float
    y: float
    z: float


@dataclass(frozen=True)
class Hand:
    points: tuple[Point, ...]
    side: Literal["left", "right"]
    # How sure the model is that it is a left or a right hand, from 0 to 1.
    side_confidence: float


class HandTracker(Protocol):
    """Anything that finds hands: MediaPipe or a fake."""

    def find_hands(self, picture: Image, milliseconds: int) -> tuple[Hand, ...]:
        """Find hands in a mirrored red-green-blue picture. The time must always go up."""
        ...

    def close(self) -> None: ...


class ModelError(Exception):
    """The hand model is missing or is not the right file."""


def real_side(label: str) -> Literal["left", "right"]:
    """MediaPipe names the hand as if the picture were not mirrored, so the names swap here.

    Checked with a real webcam: a raised right hand was called "Left" in every picture.
    """
    return "right" if label == "Left" else "left"


class MediaPipeTracker:
    def __init__(self) -> None:
        try:
            model = MODEL_PATH.read_bytes()
        except OSError as error:
            raise ModelError(
                "The hand model is missing. Run: uv run python scripts/get_model.py"
            ) from error
        if not is_genuine(model):
            raise ModelError("The hand model is damaged. Run: uv run python scripts/get_model.py")
        self._landmarker = vision.HandLandmarker.create_from_options(
            vision.HandLandmarkerOptions(
                base_options=BaseOptions(model_asset_buffer=model),
                running_mode=vision.RunningMode.VIDEO,
                num_hands=2,
            )
        )

    def find_hands(self, picture: Image, milliseconds: int) -> tuple[Hand, ...]:
        image = mp.Image(image_format=mp.ImageFormat.SRGB, data=picture)
        found = self._landmarker.detect_for_video(image, milliseconds)
        return tuple(
            Hand(
                points=tuple(Point(p.x, p.y, p.z) for p in points),
                side=real_side(side[0].category_name),
                side_confidence=side[0].score,
            )
            for points, side in zip(found.hand_landmarks, found.handedness, strict=True)
        )

    def close(self) -> None:
        self._landmarker.close()
