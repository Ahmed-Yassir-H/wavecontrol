"""The learned detector for thrown swipes."""

import copy
import json
import math
import time
from collections.abc import Callable
from dataclasses import replace
from importlib.resources import files
from typing import Any

import numpy as np
import pytest

from made_up_hands import ASPECT, Shape, Stage, make_hand
from throwing import thrown_hand
from wavecontrol.actions import Action
from wavecontrol.gestures import read_hand
from wavecontrol.throws import (
    MODEL_FILE,
    NAMES,
    ThrowDetector,
    ThrowModel,
    Tree,
    as_row,
    describe,
    fast_direction,
    read_model,
    shipped_model,
)
from wavecontrol.tracking import Hand

# One question: is the speed at most 5? If so, probably not a throw.
SIMPLE = {
    "names": list(NAMES),
    "start": 0.0,
    "trees": [
        {
            "number": [0, -1, -1],
            "limit": [5.0, 0.0, 0.0],
            "left": [1, 0, 0],
            "right": [2, 0, 0],
            "value": [0.0, -4.0, 4.0],
        }
    ],
}


def numbers(speed: float) -> Any:
    return np.array([speed] + [0.0] * (len(NAMES) - 1))


def path_of(hands: Callable[[float], Hand], seconds: float, fps: int = 30) -> Any:
    rows = [
        as_row(n / fps, read_hand(hands(n / fps), ASPECT), ASPECT)
        for n in range(round(seconds * fps))
    ]
    return np.array(rows)


def test_trees_answer_step_by_step() -> None:
    model = read_model(SIMPLE)
    assert model.sure(numbers(5.0)) == pytest.approx(1 / (1 + math.exp(4)))
    assert model.sure(numbers(5.1)) == pytest.approx(1 / (1 + math.exp(-4)))
    both = ThrowModel(1.0, model.trees * 2)
    assert both.sure(numbers(9)) == pytest.approx(1 / (1 + math.exp(-9)))


@pytest.mark.parametrize(
    ("key", "value"),
    [
        ("left", [0, 0, 0]),  # Would go round in circles forever.
        ("right", [7, 0, 0]),  # There is no such node.
        ("number", [999, -1, -1]),  # There is no such number.
        ("number", [-2, -1, -1]),
        ("value", [0.0, float("nan"), 4.0]),
        ("limit", [float("inf"), 0.0, 0.0]),
    ],
)
def test_damaged_model_is_refused(key: str, value: list[float]) -> None:
    content = copy.deepcopy(SIMPLE)
    content["trees"][0][key] = value  # type: ignore[index]
    with pytest.raises(ValueError, match="damaged"):
        read_model(content)


def test_model_for_other_numbers_is_refused() -> None:
    with pytest.raises(ValueError, match="other numbers"):
        read_model(SIMPLE | {"names": ["speed"]})


def test_shipped_model_is_plain_numbers_and_gives_credit() -> None:
    text = files("wavecontrol").joinpath(MODEL_FILE).read_text(encoding="utf-8")
    content = json.loads(text)
    assert set(content) == {"about", "data", "people", "names", "start", "trees"}
    assert "Benitez-Garcia" in content["data"]
    assert "CC BY 4.0" in content["data"]
    assert content["people"] == 37, "only the training people"
    assert len(text) < 1_000_000
    assert shipped_model().trees


def test_left_and_right_are_judged_in_the_same_way() -> None:
    right = path_of(lambda t: thrown_hand(t, 0.3, 0.7), 0.65)
    mirrored = path_of(lambda t: mirror(thrown_hand(t, 0.3, 0.7)), 0.65)
    for path, direction in ((right, 1), (mirrored, -1)):
        fast = fast_direction(path)
        assert fast is not None
        assert fast[0] == direction
    first, second = (describe(path, *fast_direction(path)) for path in (right, mirrored))  # type: ignore[misc]
    assert first == pytest.approx(second, abs=1e-6)
    assert len(first) == len(NAMES)


def mirror(hand: Hand) -> Hand:
    points = tuple(type(p)(1 - p.x, p.y, p.z) for p in hand.points)
    return Hand(points, "left", hand.side_confidence)


def test_slow_or_still_hands_are_never_looked_at() -> None:
    always = ThrowModel(50.0, ())  # Would say yes to everything.
    detector = ThrowDetector(0.5, always)
    for picture in range(120):
        reading = read_hand(make_hand("palm", 0.3 + 0.0008 * picture), ASPECT)
        assert detector.update(picture / 30, reading, ASPECT) is None


def test_a_broken_path_starts_again() -> None:
    always = ThrowDetector(0.5, ThrowModel(50.0, ()))
    here, there = (read_hand(make_hand("fist", x), ASPECT) for x in (0.3, 0.7))
    for picture in range(10):
        always.update(picture / 30, here, ASPECT)
    # Half a second later the hand is somewhere else. Nobody knows how it got there.
    assert always.update(0.9, there, ASPECT) is None
    assert always.update(0.93, there, ASPECT) is None


# Together with the controller and the detector of the app


@pytest.mark.parametrize("fps", [15, 30])
@pytest.mark.parametrize("closed", ["fist", "half", "point"])
def test_moving_a_closed_hand_is_not_a_throw(fps: int, closed: Shape) -> None:
    stage = Stage(fps)
    stage.play(1.2, lambda t: (thrown_hand(t, 0.35, 0.65, closed=closed, opens=False),))
    assert stage.fired == []


@pytest.mark.parametrize("fps", [15, 30])
def test_opening_the_hand_slowly_is_not_a_throw(fps: int) -> None:
    stage = Stage(fps)
    stage.play(3, lambda t: (thrown_hand(t, 0.35, 0.65, seconds=2.2),))
    assert stage.fired == []


def always_a_throw() -> Stage:
    """A controller whose detector says yes to every fast movement."""
    stage = Stage()
    setup = replace(stage.controller.setup, throw_model=ThrowModel(50.0, ()))
    stage.controller.setup = setup
    return stage


def test_a_throw_counts_once_and_coming_back_is_ignored() -> None:
    stage = always_a_throw()
    stage.play(1.0, lambda t: (thrown_hand(t, 0.35, 0.65),))
    stage.play(1.0, lambda t: (thrown_hand(t, 0.65, 0.35, rest=0.1),))
    assert stage.fired == [Action.NEXT_SLIDE]


def test_two_throws_the_same_way() -> None:
    stage = always_a_throw()
    for _ in range(2):
        stage.play(1.0, lambda t: (thrown_hand(t, 0.65, 0.35),))
        stage.nothing(1)
    assert stage.fired == [Action.PREVIOUS_SLIDE] * 2


def test_throws_do_nothing_while_gestures_are_off() -> None:
    stage = always_a_throw()
    stage.hold(1.3, "fist")
    stage.play(1.0, lambda t: (thrown_hand(t, 0.5, 0.8),))
    assert stage.switched == 1
    assert stage.fired == []


def test_it_is_fast_enough() -> None:
    path = path_of(lambda t: thrown_hand(t, 0.3, 0.7), 0.65)
    model = shipped_model()
    begin = time.perf_counter()
    for _ in range(100):
        fast = fast_direction(path)
        assert fast is not None
        model.sure(describe(path, *fast))
    assert (time.perf_counter() - begin) / 100 < 0.01


def test_simple_tree_can_be_read() -> None:
    tree = Tree((0, -1, -1), (1.0, 0.0, 0.0), (1, 0, 0), (2, 0, 0), (0.0, 2.0, 3.0))
    assert tree.answer([0.5]) == 2.0
    assert tree.answer([1.5]) == 3.0
