"""From a picture to an action, with the real hand tracking and painted hands."""

import time
from collections.abc import Callable

import pytest

from drawn_hands import paint
from fakes import wait_until
from made_up_hands import make_hand
from wavecontrol.actions import Action, RecordingPerformer
from wavecontrol.camera import Image
from wavecontrol.control import Controller
from wavecontrol.engine import Engine
from wavecontrol.model import MODEL_PATH
from wavecontrol.tracking import Hand, MediaPipeTracker

pytestmark = pytest.mark.skipif(not MODEL_PATH.exists(), reason="run scripts/get_model.py first")


class PaintedCamera:
    def __init__(self, scene: Callable[[float], tuple[Hand, ...]]) -> None:
        self._scene = scene
        self._start = time.perf_counter()

    def read(self) -> Image:
        time.sleep(0.02)
        return paint(self._scene(time.perf_counter() - self._start))

    def release(self) -> None: ...


def run(scene: Callable[[float], tuple[Hand, ...]]) -> tuple[Engine, RecordingPerformer]:
    fake = RecordingPerformer()
    engine = Engine(lambda: PaintedCamera(scene), MediaPipeTracker, Controller(fake))
    engine.start()
    return engine, fake


@pytest.mark.parametrize("side", ["left", "right"])
def test_painted_palm_is_seen_and_plays_or_pauses(side: str) -> None:
    hand = make_hand("palm", 0.5, 0.45, 0.24, side)  # type: ignore[arg-type]
    engine, fake = run(lambda _: (hand,))
    wait_until(lambda: fake.actions == [Action.PLAY_PAUSE], seconds=15)
    result = engine.latest
    assert engine.stop()
    assert result is not None
    assert [found.side for found in result.hands] == [side]


def test_painted_finger_moves_the_laser() -> None:
    engine, fake = run(lambda _: (make_hand("point", 0.5, 0.45, 0.24),))
    wait_until(lambda: any(command.position for command in fake.commands), seconds=15)
    assert engine.stop()
    assert set(fake.actions) == {Action.POINTER}


def test_empty_wall_does_nothing() -> None:
    engine, fake = run(lambda _: ())
    wait_until(lambda: engine.latest is not None, seconds=15)
    time.sleep(1)
    assert engine.stop()
    assert fake.commands == []
