import json
import random
import time
from pathlib import Path
from typing import Any, Literal

import pytest

from fakes import wait_until
from made_up_hands import ASPECT, Shape, Stage, make_hand
from wavecontrol.actions import Action
from wavecontrol.control import Mode, Setup
from wavecontrol.custom import (
    EXAMPLES_NEEDED,
    MOST_GESTURES,
    NUMBER_COUNT,
    CustomGesture,
    CustomGestures,
    Examples,
    Numbers,
    Recogniser,
    describe,
    look_alikes,
)
from wavecontrol.gestures import Gesture
from wavecontrol.tracking import Hand
from wavecontrol.ui.words import GESTURES


def hands(shape: Shape, seed: int = 1, count: int = EXAMPLES_NEEDED) -> list[Hand]:
    """The same shape, shown in slightly different ways, as people do."""
    r = random.Random(seed)
    return [
        make_hand(
            shape, r.uniform(0.4, 0.6), 0.5, r.uniform(0.18, 0.26), tilt=r.uniform(-8, 8), shake=r
        )
        for _ in range(count)
    ]


def numbers(shape: Shape, seed: int = 1) -> list[Numbers]:
    return [describe(hand, ASPECT) for hand in hands(shape, seed)]


@pytest.fixture
def two(tmp_path: Path) -> CustomGestures:
    gestures = CustomGestures(tmp_path / "gestures.json")
    gestures.add("Peace", numbers("peace"))
    gestures.add("Horns", numbers("horns"))
    return gestures


def test_shape_does_not_depend_on_place_size_or_side() -> None:
    here = describe(make_hand("peace", 0.3, 0.4, 0.15, "right"), ASPECT)
    there = describe(make_hand("peace", 0.7, 0.6, 0.35, "left"), ASPECT)
    assert here == pytest.approx(there, abs=0.001)


def test_thumbs_up_and_down_are_different() -> None:
    up, down = make_hand("peace"), make_hand("peace", tilt=180)
    one = CustomGesture("custom-1", "Up", tuple(numbers("peace")))
    assert Recogniser([one]).recognise(describe(up, ASPECT))[0] == "custom-1"
    assert Recogniser([one]).recognise(describe(down, ASPECT))[0] is None


@pytest.mark.parametrize("side", ["left", "right"])
def test_new_examples_are_recognised(two: CustomGestures, side: Literal["left", "right"]) -> None:
    names: tuple[tuple[Shape, str], ...] = (("peace", "custom-1"), ("horns", "custom-2"))
    for shape, number in names:
        found = [two.find(make_hand(shape, tilt=t, side=side), ASPECT) for t in (-10, 0, 10)]
        assert [name for name, _ in found] == [number] * 3
        assert all(sure >= 0.6 for _, sure in found)


@pytest.mark.parametrize("shape", ["palm", "fist", "point", "half", "cup", "edge"])
def test_other_shapes_are_unknown(two: CustomGestures, shape: Shape) -> None:
    assert two.find(make_hand(shape), ASPECT)[0] is None


def test_without_custom_gestures_nothing_is_found(tmp_path: Path) -> None:
    empty = CustomGestures(tmp_path / "gestures.json")
    assert empty.find(make_hand("peace"), ASPECT) == (None, 0.0)


def test_similar_gestures_are_noticed(two: CustomGestures) -> None:
    again = look_alikes(hands("peace", seed=5), ASPECT, two.all, GESTURES)
    assert again[0].name == "Peace"
    assert again[0].share > 0.8
    palm = look_alikes(hands("palm"), ASPECT, two.all, GESTURES)
    assert [found.name for found in palm] == ["Open palm"]
    assert look_alikes(hands("horns"), ASPECT, two.all[:1], GESTURES) == []


def test_saved_gestures_are_loaded_and_learned_again(two: CustomGestures, tmp_path: Path) -> None:
    again = CustomGestures(tmp_path / "gestures.json")
    assert again.all == two.all
    wait_until(lambda: again.find(make_hand("peace"), ASPECT)[0] == "custom-1")


def test_file_has_only_names_and_numbers(two: CustomGestures, tmp_path: Path) -> None:
    content = json.loads((tmp_path / "gestures.json").read_text())
    for gesture in content:
        assert set(gesture) == {"number", "name", "examples"}
        assert len(gesture["examples"]) == EXAMPLES_NEEDED
        for example in gesture["examples"]:
            assert len(example) == NUMBER_COUNT == 40
            assert all(isinstance(value, float) for value in example)
    assert [path.name for path in tmp_path.iterdir()] == ["gestures.json"]


def test_rename_and_delete(two: CustomGestures, tmp_path: Path) -> None:
    two.rename("custom-1", "  Victory ")
    assert [gesture.name for gesture in two.all] == ["Victory", "Horns"]
    assert two.find(make_hand("peace"), ASPECT)[0] == "custom-1"
    two.delete("custom-1")
    assert two.find(make_hand("peace"), ASPECT)[0] is None
    text = (tmp_path / "gestures.json").read_text()
    assert "Victory" not in text
    assert len(json.loads(text)) == 1
    # A new gesture must not get the actions of a deleted one that was made later.
    assert two.add("Three", numbers("peace")).number == "custom-3"


def test_names_are_checked(two: CustomGestures) -> None:
    built_in = list(GESTURES.values())
    assert two.name_problem("New", built_in) is None
    for bad in ("", "   ", "x" * 31, "peace", "PEACE ", "Open palm", "fist"):
        assert two.name_problem(bad, built_in), bad
    assert two.name_problem("Peace", built_in, own="custom-1") is None


def test_too_few_examples_and_too_many_gestures_are_refused(tmp_path: Path) -> None:
    gestures = CustomGestures(tmp_path / "gestures.json")
    with pytest.raises(ValueError, match="examples"):
        gestures.add("Few", numbers("peace")[:5])
    for number in range(MOST_GESTURES):
        gestures.add(f"Gesture {number}", numbers("peace", number))
    with pytest.raises(ValueError, match="many"):
        gestures.add("One more", numbers("horns"))


@pytest.mark.parametrize(
    "bad",
    [
        3,
        {},
        {"number": "custom-9", "name": "No examples", "examples": []},
        {"number": "../x", "name": "Bad number", "examples": "good"},
        {"number": "custom-9", "name": "", "examples": "good"},
        {"number": "custom-9", "name": 5, "examples": "good"},
        {"number": "custom-9", "name": "Short", "examples": [[0.0] * 3] * EXAMPLES_NEEDED},
        {"number": "custom-9", "name": "Text", "examples": [["a"] * 40] * EXAMPLES_NEEDED},
        {"number": "custom-9", "name": "Nan", "examples": [[float("nan")] * 40] * 30},
        {"number": "custom-9", "name": "Huge", "examples": [[1e9] * 40] * EXAMPLES_NEEDED},
        {"number": "custom-1", "name": "Same number", "examples": "good"},
    ],
)
def test_one_damaged_gesture_does_not_harm_the_others(tmp_path: Path, bad: Any) -> None:
    good = {"number": "custom-1", "name": "Good", "examples": numbers("peace")}
    if isinstance(bad, dict) and bad.get("examples") == "good":
        bad = bad | {"examples": numbers("horns")}
    path = tmp_path / "gestures.json"
    path.write_text(json.dumps([good, bad]))
    gestures = CustomGestures(path)
    assert [gesture.name for gesture in gestures.all] == ["Good"]
    assert gestures.problem


def test_damaged_file_does_not_stop_the_app(tmp_path: Path) -> None:
    path = tmp_path / "gestures.json"
    path.write_text("[{")
    gestures = CustomGestures(path)
    assert gestures.all == ()
    assert gestures.problem
    gestures.add("Peace", numbers("peace"))
    assert len(CustomGestures(path).all) == 1


def test_examples_are_collected_slowly_and_checked() -> None:
    examples = Examples()
    good = (make_hand("peace"),)
    assert examples.offer(0.0, ()) == "No hand in view."
    assert examples.offer(0.0, (*good, *good)) == "Show only one hand."
    assert examples.offer(0.0, (make_hand("peace", x=0.99),)) == (
        "Keep your whole hand in the picture."
    )
    assert examples.hands == []
    for picture in range(300):
        examples.offer(picture / 30, good)
    assert len(examples.hands) == EXAMPLES_NEEDED // 2, "the hand must be lowered first"
    assert not examples.done
    assert "lower your hand" in (examples.offer(11, good) or "")


def test_a_gesture_is_shown_twice() -> None:
    examples = Examples()
    good = (make_hand("peace"),)

    def show(start: float, seconds: float, hands: tuple[Hand, ...]) -> str | None:
        for picture in range(round(seconds * 30)):
            message = examples.offer(start + picture / 30, hands)
        return message

    show(0, 3, good)
    assert "lower your hand" in (show(3, 0.2, ()) or "")
    show(3.2, 0.5, good)  # It was not away long enough.
    assert len(examples.hands) == EXAMPLES_NEEDED // 2
    assert show(4, 0.6, ()) == "Now show the same gesture again."
    assert show(4.6, 3, good) is None
    assert examples.done
    assert len(examples.hands) == EXAMPLES_NEEDED


# Together with the controller


def stage_with(custom: CustomGestures, action: Action | None, mode: Mode = Mode.SLIDES) -> Stage:
    stage = Stage(mode=mode)
    normal = Setup().gesture_map
    choices = {m: dict(gestures) for m, gestures in normal.items()}
    if action:
        choices[Mode.SLIDES]["custom-1"] = action
    stage.controller.setup = Setup(gesture_map=choices, custom=custom)
    return stage


@pytest.mark.parametrize("fps", [15, 30])
def test_custom_gesture_fires_once_after_its_hold_time(two: CustomGestures, fps: int) -> None:
    stage = stage_with(two, Action.NEXT_TRACK)
    stage.fps = fps
    status = stage.hold(0.5, "peace")
    assert status.gesture == "custom-1"
    assert status.confidence >= 0.6
    assert stage.fired == []
    stage.hold(4, "peace")
    assert stage.fired == [Action.NEXT_TRACK]
    stage.hold(0.5, "half")
    stage.hold(1.2, "peace")
    assert stage.fired == [Action.NEXT_TRACK] * 2


def test_custom_gesture_without_an_action_does_nothing(two: CustomGestures) -> None:
    stage = stage_with(two, None)
    stage.hold(3, "peace")
    assert stage.nothing_happened()


def test_custom_gesture_only_works_in_its_mode(two: CustomGestures) -> None:
    stage = stage_with(two, Action.NEXT_TRACK, Mode.MUSIC)
    stage.hold(3, "peace")
    assert stage.nothing_happened()


def test_custom_gesture_is_off_after_a_fist(two: CustomGestures) -> None:
    stage = stage_with(two, Action.NEXT_TRACK)
    stage.hold(1.3, "fist")
    stage.hold(3, "peace")
    assert stage.fired == []


def test_changing_between_custom_gestures_starts_the_hold_again(two: CustomGestures) -> None:
    stage = stage_with(two, Action.NEXT_TRACK)
    for _ in range(5):
        stage.hold(0.5, "horns")
        stage.hold(0.5, "peace")
    assert stage.fired == []


def test_built_in_gestures_still_work_beside_custom_ones(two: CustomGestures) -> None:
    stage = stage_with(two, Action.NEXT_TRACK)
    stage.hold(1.8, "palm")
    assert stage.fired == [Action.PLAY_PAUSE]
    assert stage.statuses[-1].gesture is Gesture.OPEN_PALM


def test_recognising_is_fast_enough(two: CustomGestures) -> None:
    hand = make_hand("half")
    begin = time.perf_counter()
    for _ in range(50):
        two.find(hand, ASPECT)
    assert (time.perf_counter() - begin) / 50 < 0.02
