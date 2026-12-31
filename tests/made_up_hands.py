"""Draws hands from numbers, and plays them to the controller with a fake clock."""

import math
import random
from collections.abc import Callable
from typing import Literal

from wavecontrol.actions import Action, RecordingPerformer
from wavecontrol.control import Controller, Limits, Mode, Status
from wavecontrol.tracking import Hand, Point

ASPECT = 4 / 3
Place = tuple[float, float]
Shape = Literal["palm", "fist", "point", "pinch", "half", "cup", "edge", "peace", "horns"]

# A right hand with the palm to the camera. The wrist is 0,0 and the middle knuckle is 1 away.
KNUCKLES: tuple[Place, ...] = ((-0.33, 0.93), (-0.08, 1.0), (0.18, 0.95), (0.42, 0.82))
THUMB_OUT: tuple[Place, ...] = ((-0.3, 0.2), (-0.6, 0.45), (-0.85, 0.65), (-1.05, 0.85))
THUMB_IN: tuple[Place, ...] = ((-0.3, 0.2), (-0.45, 0.45), (-0.4, 0.7), (-0.15, 0.75))
# How far each joint lies beyond the knuckle, along the finger.
STRAIGHT, HALF, CURLED = (0.38, 0.6, 0.8), (0.35, 0.3, 0.05), (0.3, 0.1, -0.25)


def finger(
    knuckle: Place, joints: tuple[float, ...], direction: Place | None = None
) -> list[Place]:
    length = math.hypot(*knuckle)
    dx, dy = direction or (knuckle[0] / length, knuckle[1] / length)
    return [knuckle, *((knuckle[0] + dx * j, knuckle[1] + dy * j) for j in joints)]


def make_hand(
    shape: Shape,
    x: float = 0.5,
    y: float = 0.5,
    size: float = 0.22,
    side: Literal["left", "right"] = "right",
    tilt: float = 0.0,
    shake: random.Random | None = None,
) -> Hand:
    """x and y are the middle of the palm, from 0 to 1. Tilt is in degrees."""
    thumb = THUMB_IN if shape in ("fist", "half", "peace", "horns") else THUMB_OUT
    if shape in ("palm", "edge"):
        fingers = [finger(k, STRAIGHT) for k in KNUCKLES]
    elif shape == "fist":
        fingers = [finger(k, CURLED) for k in KNUCKLES]
    elif shape == "half":  # Relaxed, as when typing or touching the face.
        fingers = [finger(k, HALF) for k in KNUCKLES]
    elif shape in ("peace", "horns"):  # Not built in, so they can be custom gestures.
        up = (0, 1) if shape == "peace" else (0, 3)
        fingers = [finger(k, STRAIGHT if i in up else CURLED) for i, k in enumerate(KNUCKLES)]
    elif shape == "cup":  # Around a cup: the fingers go sideways and the thumb is near them.
        fingers = [finger(k, STRAIGHT, (0.97, 0.2)) for k in KNUCKLES]
        tip = fingers[0][3]
        thumb = (*THUMB_OUT[:3], (tip[0] - 0.3, tip[1] - 0.25))
    else:
        fingers = [finger(KNUCKLES[0], STRAIGHT), *(finger(k, CURLED) for k in KNUCKLES[1:])]
        if shape == "pinch":
            fingers[0] = [KNUCKLES[0], (-0.5, 1.25), (-0.62, 1.25), (-0.7, 1.1)]
            thumb = (*THUMB_OUT[:2], (-0.72, 0.8), (-0.75, 1.0))

    points = [(0.0, 0.0), *thumb, *(joint for joints in fingers for joint in joints)]
    if shape == "edge":  # Seen from the side, the palm has almost no width.
        points = [(px * 0.15, py) for px, py in points]
    if side == "left":
        points = [(-px, py) for px, py in points]
    angle = math.radians(tilt)
    turned = [
        (px * math.cos(angle) + py * math.sin(angle), py * math.cos(angle) - px * math.sin(angle))
        for px, py in points
    ]
    palm = [turned[i] for i in (0, 5, 9, 13, 17)]
    middle = (sum(p[0] for p in palm) / 5, sum(p[1] for p in palm) / 5)

    def wobble() -> float:
        return shake.gauss(0, 0.004) if shake else 0.0

    return Hand(
        tuple(
            Point(
                x + (px - middle[0]) * size / ASPECT + wobble(),
                y - (py - middle[1]) * size + wobble(),
                0.0,
            )
            for px, py in turned
        ),
        side,
        0.95,
    )


class Stage:
    """Plays made-up hands to the real controller, with fake actions and a fake clock."""

    def __init__(self, fps: float = 30, mode: Mode = Mode.SLIDES, limits: Limits | None = None):
        self.fake = RecordingPerformer()
        self.controller = Controller(self.fake, mode, limits)
        self.fps = fps
        self.time = 100.0
        self.statuses: list[Status] = []
        self.shake = random.Random(1)

    def play(self, seconds: float, hands: Callable[[float], tuple[Hand, ...]]) -> Status:
        """Show hands(t) for some seconds, where t runs from 0."""
        pictures = max(1, round(seconds * self.fps))
        for number in range(pictures):
            self.time += 1 / self.fps
            shown = hands(number / self.fps)
            self.statuses.append(self.controller.update(self.time, shown, ASPECT))
        return self.statuses[-1]

    def hold(self, seconds: float, shape: Shape, x: float = 0.5, y: float = 0.5) -> Status:
        return self.play(seconds, lambda _: (make_hand(shape, x, y, shake=self.shake),))

    def nothing(self, seconds: float) -> Status:
        return self.play(seconds, lambda _: ())

    def swipe(self, start: float, end: float, seconds: float = 0.35, rest: float = 0.4) -> None:
        self.hold(rest, "palm", start)
        self.play(
            seconds,
            lambda t: (make_hand("palm", start + (end - start) * t / seconds, shake=self.shake),),
        )

    @property
    def fired(self) -> list[Action]:
        """Everything that happened, without the steady stream from volume and pointer."""
        streams = (Action.VOLUME, Action.POINTER)
        return [action for action in self.fake.actions if action not in streams]

    @property
    def volume(self) -> float:
        return sum(command.change for command in self.fake.commands)

    @property
    def switched(self) -> int:
        return sum(status.switched for status in self.statuses)

    def nothing_happened(self) -> bool:
        return not self.fake.commands and not self.switched
