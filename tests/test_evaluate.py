"""Checks the measuring tool with a tiny made-up dataset, where the right answers are known."""

import json
import subprocess
import zipfile
from collections.abc import Callable
from pathlib import Path
from typing import Any

import pytest

from evaluate import Score, allow_final_test, likely_range, report, score_people, score_video
from ipn_data import ANNOTATIONS, FPS, LANDMARKS, THROW_LEFT, THROW_RIGHT, Video, read_split
from made_up_hands import make_hand
from wavecontrol.actions import Action
from wavecontrol.control import Limits
from wavecontrol.tracking import Hand

Hands = tuple[Hand, ...]
Part = tuple[int, float, Callable[[float], Hands]]  # Gesture number, seconds, and the hands.


def still(shape: Any = "half", x: float = 0.5) -> Callable[[float], Hands]:
    return lambda _: (make_hand(shape, x),)


def throw(start: float, end: float) -> Callable[[float], Hands]:
    """Rest, move fast, and rest again."""

    def at(t: float) -> Hands:
        share = min(1.0, max(0.0, (t - 0.4) / 0.35))
        return (make_hand("palm", start + (end - start) * share),)

    return at


def nobody(_: float) -> Hands:
    return ()


def write_video(parts: list[Part]) -> tuple[dict[str, Any], str]:
    """The same format as the real files: not mirrored, and counted from 1."""
    pictures: dict[str, Any] = {}
    labels = []
    for gesture, seconds, hands in parts:
        first = len(pictures) + 1
        for number in range(round(seconds * FPS)):
            pictures[f"video_{len(pictures) + 1:06d}.jpg"] = {
                "hand_landmarks": [
                    {
                        "handedness": hand.side.capitalize(),
                        "landmarks": {
                            str(i): [1 - p.x, p.y, p.z] for i, p in enumerate(hand.points)
                        },
                    }
                    for hand in hands(number / FPS)
                ]
            }
        labels.append(f"{gesture}, {first}, {len(pictures)}")
    return pictures, "\n".join(labels) + "\n"


def write_dataset(folder: Path, train: dict[str, list[Part]], test: dict[str, list[Part]]) -> None:
    with (
        zipfile.ZipFile(folder / ANNOTATIONS, "w") as labels,
        zipfile.ZipFile(folder / LANDMARKS, "w") as points,
    ):
        for which, videos in (("train", train), ("test", test)):
            labels.writestr(f"splits/{which}_list.txt", "".join(f"{name}\n" for name in videos))
            for name, parts in videos.items():
                pictures, text = write_video(parts)
                points.writestr(f"landmarks_mp_hands/{name}.json", json.dumps(pictures))
                labels.writestr(f"temporal_annotations/{name}.txt", text)


def one_video(folder: Path, parts: list[Part]) -> Video:
    write_dataset(folder, {"1CM1_4_R_#229": parts}, {"1CM1_1_R_#217": [(0, 1, nobody)]})
    (video,) = read_split("train", folder)
    return video


def test_points_are_mirrored_and_sides_are_kept(tmp_path: Path) -> None:
    video = one_video(tmp_path, [(0, 1, still("palm", 0.3))])
    _, (hand,) = next(video.pictures())
    assert hand.side == "right"
    assert hand.points[9].x == pytest.approx(make_hand("palm", 0.3).points[9].x, abs=1e-5)
    assert video.person == "1CM1_4"
    assert video.seconds == pytest.approx(1)


def test_correct_missed_and_wrong_throws(tmp_path: Path) -> None:
    left, right = Action.PREVIOUS_SLIDE, Action.NEXT_SLIDE
    video = one_video(
        tmp_path,
        [
            (0, 1, nobody),
            (THROW_RIGHT, 1, throw(0.3, 0.7)),
            (0, 5, nobody),
            (THROW_LEFT, 1, throw(0.7, 0.3)),
            (0, 5, nobody),
            (THROW_LEFT, 1, throw(0.3, 0.7)),  # Labelled left, but it goes right.
            (0, 5, nobody),
            (THROW_RIGHT, 1, still("palm")),  # The hand does not move.
            (0, 5, nobody),
        ],
    )
    score = score_video(video, Limits())
    assert score.throws == {
        (right, right): 1,
        (left, left): 1,
        (left, right): 1,
        (right, "missed"): 1,
    }
    assert score.correct == 0.5
    assert not score.false_natural
    assert len(score.waits) == 2
    assert all(0.4 < wait < 0.8 for wait in score.waits)


def test_actions_in_natural_movement_are_false_triggers(tmp_path: Path) -> None:
    video = one_video(
        tmp_path,
        [
            (0, 1, throw(0.3, 0.7)),
            (0, 5, nobody),
            (0, 2, still("palm")),
            (0, 1, nobody),
            (0, 2, still("fist")),
            (0, 1, nobody),
            (0, 2, still("fist")),  # Gestures were turned on again, so this counts too.
        ],
    )
    score = score_video(video, Limits())
    assert score.false_natural == {"next_slide": 1, "play_pause": 1, "fist switch": 2}
    assert score.swipes_per_hour() == pytest.approx(3600 / 14)
    assert score.total == 0


def test_pointing_is_measured(tmp_path: Path) -> None:
    score = score_video(one_video(tmp_path, [(1, 2, still("point")), (1, 2, nobody)]), Limits())
    assert score.pointing_pictures == 120
    assert 50 <= score.pointing_found <= 66
    assert score.false_other == {"pointer starts": 1}


def test_only_the_asked_people_are_read(tmp_path: Path) -> None:
    write_dataset(
        tmp_path,
        {"1CM1_4_R_#229": [(0, 1, nobody)], "1CM1_4_R_#230": [(0, 1, nobody)]},
        {"1CM1_1_R_#217": [(0, 1, nobody)]},
    )
    assert {video.person for video in read_split("train", tmp_path)} == {"1CM1_4"}
    assert {video.person for video in read_split("test", tmp_path)} == {"1CM1_1"}


def test_a_person_in_both_lists_is_refused(tmp_path: Path) -> None:
    write_dataset(
        tmp_path, {"1CM1_4_R_#229": [(0, 1, nobody)]}, {"1CM1_4_R_#230": [(0, 1, nobody)]}
    )
    with pytest.raises(ValueError, match="both"):
        read_split("train", tmp_path)


def test_whole_report(tmp_path: Path) -> None:
    good: list[Part] = [(THROW_RIGHT, 1, throw(0.3, 0.7)), (0, 2, nobody)]
    bad: list[Part] = [(THROW_RIGHT, 1, still()), (0, 2, nobody)]
    write_dataset(
        tmp_path,
        {"1CM1_4_R_#1": good, "1CM1_4_R_#2": good, "1CM1_5_R_#3": bad},
        {"1CM1_1_R_#4": good},
    )
    people = score_people(read_split("train", tmp_path), Limits(), workers=2)
    assert {name: score.correct for name, score in people.items()} == {"1CM1_4": 1, "1CM1_5": 0}
    text = report(people)
    assert "2 people, 3 swipes" in text
    assert "correct: 66.7%" in text


def test_likely_range_is_wider_when_people_differ() -> None:
    def person(good: int, missed: int) -> Score:
        score = Score()
        score.throws[("next_slide", "next_slide")] = good
        score.throws[("next_slide", "missed")] = missed
        return score

    same = likely_range([person(5, 5)] * 10)
    different = likely_range([person(10, 0), person(0, 10)] * 5)
    assert same == (0.5, 0.5)
    assert different[0] < 0.4
    assert different[1] > 0.6


def test_test_people_need_saved_settings_and_are_used_once(tmp_path: Path) -> None:
    project, uses = tmp_path / "project", tmp_path / "uses.txt"
    project.mkdir()

    def git(*args: str) -> None:
        who = ("-c", "user.name=Test", "-c", "user.email=a@example.com")
        subprocess.run(["git", *who, *args], cwd=project, check=True, capture_output=True)

    git("init")
    (project / "settings.py").write_text("1")
    assert "Save the settings" in (allow_final_test(False, uses, project) or "")
    assert not uses.exists()
    git("add", ".")
    git("-c", "commit.gpgsign=false", "commit", "-m", "saved")
    assert allow_final_test(False, uses, project) is None
    assert "already used" in (allow_final_test(False, uses, project) or "")
    assert allow_final_test(True, uses, project) is None
    assert len(uses.read_text().splitlines()) == 2
