"""Stand-ins for the webcam and the hand tracking, so tests need neither."""

import threading
import time
from collections.abc import Callable

import numpy as np

from wavecontrol.actions import RecordingPerformer
from wavecontrol.camera import Image
from wavecontrol.control import Controller
from wavecontrol.engine import Engine
from wavecontrol.tracking import POINTS_PER_HAND, Hand, Point


def picture(brightness: int = 128) -> Image:
    return np.full((48, 64, 3), brightness, dtype=np.uint8)


def hand(x: float = 0.5) -> Hand:
    return Hand(tuple(Point(x, i / 21, 0.0) for i in range(POINTS_PER_HAND)), "right", 0.9)


class FakeCamera:
    def __init__(self, seconds_per_picture: float = 0.005, brightness: int = 128) -> None:
        self.seconds_per_picture = seconds_per_picture
        self.brightness = brightness
        self.unplugged = False
        self.pictures = 0
        self.released = 0

    def read(self) -> Image | None:
        time.sleep(self.seconds_per_picture)
        if self.unplugged:
            return None
        self.pictures += 1
        return picture(self.brightness)

    def release(self) -> None:
        self.released += 1


class FakeTracker:
    def __init__(self, hands: tuple[Hand, ...] = (), seconds: float = 0.0) -> None:
        self.hands = hands
        self.seconds = seconds
        self.times: list[int] = []
        self.closed = threading.Event()
        self.broken = False

    def find_hands(self, picture: Image, milliseconds: int) -> tuple[Hand, ...]:
        if self.broken:
            raise RuntimeError("broken on purpose")
        time.sleep(self.seconds)
        self.times.append(milliseconds)
        return self.hands

    def close(self) -> None:
        self.closed.set()


def fake_controller() -> Controller:
    return Controller(RecordingPerformer())


def make_engine(
    camera: FakeCamera, tracker: FakeTracker | None = None, controller: Controller | None = None
) -> Engine:
    chosen = tracker or FakeTracker()
    return Engine(lambda: camera, lambda: chosen, controller or fake_controller())


def wait_until(condition: Callable[[], bool], seconds: float = 5.0) -> None:
    end = time.monotonic() + seconds
    while not condition():
        assert time.monotonic() < end, "waited too long"
        time.sleep(0.002)
