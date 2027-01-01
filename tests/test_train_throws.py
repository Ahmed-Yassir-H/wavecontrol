"""The script that teaches the throw detector, with a tiny made-up dataset."""

import json
from pathlib import Path
from typing import Any

import numpy as np
import pytest

import train_throws
from ipn_data import THROW_LEFT, THROW_RIGHT, Segment, Video, read_split
from test_evaluate import Part, nobody, still, write_dataset
from throwing import thrown_hand
from train_throws import (
    NO_THROW,
    THROW,
    UNCLEAR,
    Moments,
    as_json,
    check_group,
    find_moments,
    fired,
    label,
    learn,
    score,
    verify,
)
from wavecontrol.throws import FAST, NAMES, read_model


def throwing(number: int) -> list[Part]:
    """Throws to both sides, and a closed hand that moves in the same way."""
    a, b = 0.3 + 0.01 * number, 0.7 - 0.01 * number
    parts: list[Part] = []
    for _ in range(3):
        parts += [
            (THROW_RIGHT, 1, lambda t: (thrown_hand(t, a, b),)),
            (0, 3, nobody),
            (THROW_LEFT, 1, lambda t: (thrown_hand(t, b, a),)),
            (0, 3, nobody),
            (0, 1, lambda t: (thrown_hand(t, a, b, opens=False),)),
            (0, 1, lambda t: (thrown_hand(t, b, a, opens=False),)),
            (0, 1, still("half")),
        ]
    return parts


@pytest.fixture(scope="module")
def videos(tmp_path_factory: pytest.TempPathFactory) -> list[Video]:
    folder = tmp_path_factory.mktemp("data")
    people = {f"1CM1_{person}_R_#{person}": throwing(person) for person in range(5)}
    write_dataset(folder, people, {"1CM1_9_R_#99": [(0, 1, nobody)]})
    return read_split("train", folder)


@pytest.fixture(scope="module")
def moments(videos: list[Video]) -> list[Moments]:
    return [find_moments(video, every) for every in (1, 2) for video in videos]


def test_labels() -> None:
    segments = (Segment(0, 0, 1), Segment(THROW_RIGHT, 1, 2), Segment(0, 2, 4))
    assert label(segments, 1.5, 1) == THROW
    assert label(segments, 1.5, -1) == NO_THROW
    assert label(segments, 2.3, -1) == UNCLEAR
    assert label(segments, 0.5, 1) == NO_THROW
    assert label(segments, 3, 1) == NO_THROW


def test_only_fast_moments_are_used(moments: list[Moments]) -> None:
    for video in moments:
        assert len(video.times)
        assert video.numbers.shape == (len(video.times), len(NAMES))
        assert np.isfinite(video.numbers).all()
        assert (video.numbers[:, 0] >= FAST).all()
        assert set(video.labels) == {THROW, NO_THROW, UNCLEAR} or UNCLEAR not in video.labels


def test_it_learns_and_the_saved_numbers_give_the_same_answers(moments: list[Moments]) -> None:
    model = learn(moments)
    content = json.loads(json.dumps(as_json(model, people=5)))
    verify(read_model(content), model, moments)
    for video in moments[:5]:
        video.sure = model.predict_proba(video.numbers)[:, 1]
    good, false = score(moments[:5], 0.6)
    assert good >= 0.9
    assert false == 0


def test_different_answers_are_noticed(moments: list[Moments]) -> None:
    model = learn(moments)
    content = json.loads(json.dumps(as_json(model, people=5)))
    content["start"] += 1
    with pytest.raises(ValueError, match="differently"):
        verify(read_model(content), model, moments)


def test_nobody_is_judged_by_a_detector_that_learned_from_them(
    moments: list[Moments], monkeypatch: pytest.MonkeyPatch
) -> None:
    learned_from: list[set[str]] = []

    def watch(chosen: list[Moments]) -> Any:
        learned_from.append({m.person for m in chosen})
        return learn(chosen)

    monkeypatch.setattr(train_throws, "learn", watch)
    judged: set[str] = set()
    for group in range(train_throws.GROUPS):
        answers = check_group(group, moments, count=5)
        now = {m.person for m, sure in zip(moments[:5], answers, strict=True) if len(sure)}
        assert now
        assert now.isdisjoint(learned_from[-1])
        judged |= now
    assert judged == {m.person for m in moments}


def test_cooldown_is_like_in_the_app() -> None:
    times = np.array([1.0, 1.033, 1.5, 1.533, 2.4, 2.433, 5.6, 5.633])
    directions = np.array([1, 1, -1, -1, 1, 1, -1, -1])
    sure = np.full(8, 0.9)
    empty = np.zeros((8, len(NAMES)))
    video = Moments("a", (), times, directions, empty, np.zeros(8, np.int64), sure)
    found = list(fired(video, 0.8))
    assert [direction for _, direction in found] == [1, 1, -1]
    assert list(fired(video, 0.95)) == []


def test_it_never_reads_the_test_people(monkeypatch: pytest.MonkeyPatch, tmp_path: Path) -> None:
    asked: list[str] = []
    monkeypatch.setattr(train_throws, "is_complete", lambda: True)

    def read(split: str) -> list[Video]:
        asked.append(split)
        raise InterruptedError

    monkeypatch.setattr(train_throws, "read_split", read)
    monkeypatch.setattr("sys.argv", ["train_throws.py"])
    with pytest.raises(InterruptedError):
        train_throws.main()
    assert asked == ["train"]
