import random
from dataclasses import replace
from typing import Literal

import pytest

from made_up_hands import ASPECT, Shape, make_hand
from wavecontrol.gestures import Gesture, read_hand

SHAPES: dict[Shape, Gesture] = {
    "palm": Gesture.OPEN_PALM,
    "fist": Gesture.FIST,
    "point": Gesture.POINT,
    "pinch": Gesture.PINCH,
}


@pytest.mark.parametrize("shape", SHAPES)
@pytest.mark.parametrize("side", ["left", "right"])
@pytest.mark.parametrize("size", [0.1, 0.22, 0.4])
@pytest.mark.parametrize("tilt", [-25, 0, 25])
def test_each_shape_is_recognised(
    shape: Shape, side: Literal["left", "right"], size: float, tilt: float
) -> None:
    scores = read_hand(make_hand(shape, size=size, side=side, tilt=tilt), ASPECT).scores
    wanted = SHAPES[shape]
    assert scores[wanted] >= 0.8
    assert all(score < 0.4 for gesture, score in scores.items() if gesture is not wanted)


@pytest.mark.parametrize("tilt", [-80, 80])
def test_pointing_sideways_counts(tilt: float) -> None:
    """Many people do not point upwards, but at the screen or to the side."""
    scores = read_hand(make_hand("point", tilt=tilt), ASPECT).scores
    assert scores[Gesture.POINT] >= 0.8


@pytest.mark.parametrize("shape", ["half", "cup", "edge"])
@pytest.mark.parametrize("side", ["left", "right"])
def test_everyday_shapes_are_not_gestures(shape: Shape, side: Literal["left", "right"]) -> None:
    scores = read_hand(make_hand(shape, side=side), ASPECT).scores
    assert all(score < 0.6 for score in scores.values()), scores


@pytest.mark.parametrize("shape", SHAPES)
def test_small_shaking_does_not_matter(shape: Shape) -> None:
    shake = random.Random(2)
    readings = [read_hand(make_hand(shape, shake=shake), ASPECT) for _ in range(200)]
    good = sum(reading.scores[SHAPES[shape]] >= 0.6 for reading in readings)
    assert good >= 195


@pytest.mark.parametrize("shape", SHAPES)
def test_a_hand_that_is_cut_off_does_not_count(shape: Shape) -> None:
    reading = read_hand(make_hand(shape, x=0.99), ASPECT)
    assert set(reading.scores.values()) == {0.0}


def test_pointing_works_with_a_little_finger_that_is_only_half_curled() -> None:
    relaxed = make_hand("half")
    points = (*make_hand("point").points[:17], *relaxed.points[17:])
    scores = read_hand(replace(relaxed, points=points), ASPECT).scores
    assert scores[Gesture.POINT] >= 0.6
