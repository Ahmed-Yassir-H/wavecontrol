import json
from dataclasses import replace
from itertools import pairwise
from pathlib import Path
from typing import Any

import pytest

from wavecontrol.actions import Action
from wavecontrol.control import Limits, Mode
from wavecontrol.gestures import Gesture
from wavecontrol.settings import (
    HandChoice,
    Settings,
    SettingsStore,
    Theme,
    as_json,
    from_json,
    possible_actions,
)

CHANGED = replace(
    Settings(
        camera=1,
        camera_name="USB camera",
        mode=Mode.MUSIC,
        hand=HandChoice.LEFT,
        sensitivity=5,
        theme=Theme.DARK,
        shortcut="Ctrl+Shift+Q",
        palm_size=0.25,
        setup_done=True,
    )
    .with_choice(Mode.SLIDES, Gesture.OPEN_PALM, Action.NEXT_SLIDE)
    .with_choice(Mode.MUSIC, "custom-3", Action.PLAY_PAUSE)
)


def test_every_setting_survives_saving_and_loading(tmp_path: Path) -> None:
    path = tmp_path / "new folder" / "settings.json"
    SettingsStore(path).change(CHANGED)
    again = SettingsStore(path)
    assert again.now == CHANGED
    assert again.problem is None


def test_first_start_uses_normal_settings_without_a_warning(tmp_path: Path) -> None:
    store = SettingsStore(tmp_path / "settings.json")
    assert store.now == Settings()
    assert store.problem is None


@pytest.mark.parametrize("text", ["", "{", "not json", "\x00\x01", '{"camera": 1'])
def test_damaged_file_is_replaced_and_kept_aside(tmp_path: Path, text: str) -> None:
    path = tmp_path / "settings.json"
    path.write_text(text)
    store = SettingsStore(path)
    assert store.now == Settings()
    assert "damaged" in (store.problem or "")
    assert (tmp_path / "settings.damaged").read_text() == text
    store.change(CHANGED)
    assert SettingsStore(path).now == CHANGED


@pytest.mark.parametrize("content", [[], 3, None, "text"])
def test_file_with_the_wrong_kind_of_content(content: Any) -> None:
    assert from_json(content) == (Settings(), ["everything"])


@pytest.mark.parametrize(
    ("name", "values"),
    [
        ("camera", [-1, 999, "0", 1.5, True, None]),
        ("camera_name", [3, None, "x" * 201]),
        ("mode", ["games", 1, None, []]),
        ("hand", ["foot", 2]),
        ("sensitivity", [0, 6, 2.5, "3", True]),
        ("theme", ["pink", None]),
        ("shortcut", ["Ctrl+C", "X", "Ctrl+Alt+Delete", "Ctrl+Alt+x", "Alt+F4", 5]),
        ("palm_size", [0, 5, "big", float("nan"), float("inf")]),
        ("setup_done", [1, "yes", None]),
        ("choices", [None, [], {}, {"slides": 3, "music": {}}]),
    ],
)
def test_one_wrong_value_is_reset_and_the_others_are_kept(name: str, values: list[Any]) -> None:
    for value in values:
        settings, wrong = from_json(as_json(CHANGED) | {name: value})
        assert wrong == [name]
        assert settings == replace(CHANGED, **{name: getattr(Settings(), name)})


def test_an_edited_file_cannot_add_an_action() -> None:
    content = as_json(Settings())
    content["choices"]["slides"] = {
        "swipe_right": "delete_file",
        "swipe_left": "run_command",
        "open_palm": "volume",  # Real, but it does not fit this gesture.
        "fist": "next_slide",  # The fist always means on and off.
        "unknown": "next_slide",
        "custom-1": "next_track",
    }
    settings, _ = from_json(json.loads(json.dumps(content)))
    assert settings.choices[Mode.SLIDES] == {"custom-1": Action.NEXT_TRACK}


def test_settings_that_cannot_be_saved_still_work(tmp_path: Path) -> None:
    blocked = tmp_path / "file"
    blocked.write_text("not a folder")
    store = SettingsStore(blocked / "settings.json")
    store.change(CHANGED)
    assert store.now == CHANGED
    assert "could not be saved" in (store.problem or "")


def test_listeners_hear_only_real_changes(tmp_path: Path) -> None:
    store = SettingsStore(tmp_path / "settings.json")
    heard: list[Settings] = []
    store.listen(heard.append)
    store.change(store.now)
    store.change(CHANGED)
    assert heard == [CHANGED]


def test_choices_are_checked() -> None:
    with pytest.raises(ValueError, match="cannot"):
        Settings().with_choice(Mode.SLIDES, Gesture.PINCH, Action.NEXT_SLIDE)
    nothing = Settings().with_choice(Mode.SLIDES, Gesture.SWIPE_LEFT, None)
    assert Gesture.SWIPE_LEFT not in nothing.choices[Mode.SLIDES]
    assert Settings().choices[Mode.SLIDES][Gesture.SWIPE_LEFT], "the original does not change"
    assert "custom-3" not in CHANGED.without_gesture("custom-3").choices[Mode.MUSIC]
    assert possible_actions(Gesture.FIST) == ()


def test_sensitivity_changes_holds_and_swipes_in_the_right_direction() -> None:
    limits = [replace(Settings(), sensitivity=s).limits() for s in range(1, 6)]
    assert limits[2] == Limits()
    for calm, quick in pairwise(limits):
        assert calm.palm_hold > quick.palm_hold
        assert calm.fist_hold > quick.fist_hold
        assert calm.custom_hold > quick.custom_hold
        assert calm.swipes.distance > quick.swipes.distance
        assert calm.confidence > quick.confidence


def test_calibration_ignores_much_smaller_hands() -> None:
    assert replace(Settings(), palm_size=0.3).smallest_hand() == pytest.approx(0.15)
    assert replace(Settings(), palm_size=0.05).smallest_hand() == Settings().smallest_hand()
