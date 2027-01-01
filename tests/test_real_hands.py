"""Short clips of real hands, from people who were used for training.

The hand points are from IPN HandS by Benitez-Garcia et al., licence CC BY 4.0. The clips were
chosen because the app handles them well: see scripts/make_test_clips.py. So these tests notice
when a change breaks something, but they do not measure how accurate the app is.
"""

import json
from pathlib import Path
from typing import Any

import pytest

from wavecontrol.actions import Action, RecordingPerformer
from wavecontrol.control import Controller, Mode
from wavecontrol.tracking import Hand, Point

CONTENT = json.loads((Path(__file__).parent / "data" / "ipn_hands_clips.json").read_text("utf-8"))
ASPECT = CONTENT["width"] / CONTENT["height"]
CLIPS = CONTENT["clips"]


def play(clip: dict[str, Any], mirrored: bool = False, every: int = 1) -> list[Action]:
    """Mirrored turns every right swipe into a left one."""
    fake = RecordingPerformer()
    controller = Controller(fake, Mode.SLIDES)
    for number, picture in enumerate(clip["pictures"]):
        if number % every:
            continue
        hands = tuple(
            Hand(
                tuple(Point(1 - x if mirrored else x, y, 0.0) for x, y in hand["points"]),
                "left" if (hand["side"] == "right") == mirrored else "right",
                1.0,
            )
            for hand in picture
        )
        controller.update(number / CONTENT["pictures_per_second"], hands, ASPECT)
    return fake.actions


def name_of(clip: dict[str, Any]) -> str:
    return f"{clip['video']}-{'-'.join(clip['expected']) or 'nothing'}"


def test_the_clips_give_credit_and_come_from_many_people() -> None:
    assert "Benitez-Garcia" in CONTENT["about"]
    assert "CC BY 4.0" in CONTENT["about"]
    assert len(CLIPS) == 12
    assert len({clip["video"].rsplit("_R_", 1)[0] for clip in CLIPS}) >= 5
    for clip in CLIPS:
        assert set(clip) == {"video", "first_picture", "pictures", "expected"}


@pytest.mark.parametrize("clip", CLIPS, ids=name_of)
def test_real_hands(clip: dict[str, Any]) -> None:
    assert play(clip) == clip["expected"]


@pytest.mark.parametrize("clip", CLIPS, ids=name_of)
def test_the_same_hands_seen_in_a_mirror(clip: dict[str, Any]) -> None:
    other = {"next_slide": "previous_slide", "previous_slide": "next_slide"}
    assert play(clip, mirrored=True) == [other[action] for action in clip["expected"]]


@pytest.mark.parametrize("clip", [c for c in CLIPS if not c["expected"]], ids=name_of)
def test_calm_clips_stay_calm_with_a_slow_camera(clip: dict[str, Any]) -> None:
    assert play(clip, every=2) == []
