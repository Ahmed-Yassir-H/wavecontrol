"""Uses the real hand-tracking library, with made-up pictures instead of a camera."""

from pathlib import Path

import numpy as np
import pytest

from wavecontrol import tracking
from wavecontrol.model import MODEL_PATH
from wavecontrol.tracking import BONES, POINTS_PER_HAND, MediaPipeTracker, ModelError, real_side

needs_model = pytest.mark.skipif(not MODEL_PATH.exists(), reason="run scripts/get_model.py first")


@needs_model
def test_finds_no_hand_in_an_empty_picture() -> None:
    tracker = MediaPipeTracker()
    try:
        for step in range(3):
            assert tracker.find_hands(np.zeros((480, 640, 3), np.uint8), step * 33) == ()
    finally:
        tracker.close()


def test_missing_model_is_explained(monkeypatch: pytest.MonkeyPatch, tmp_path: Path) -> None:
    monkeypatch.setattr(tracking, "MODEL_PATH", tmp_path / "none.task")
    with pytest.raises(ModelError, match="missing"):
        MediaPipeTracker()


def test_damaged_model_is_refused(monkeypatch: pytest.MonkeyPatch, tmp_path: Path) -> None:
    damaged = tmp_path / "damaged.task"
    damaged.write_bytes(b"damaged")
    monkeypatch.setattr(tracking, "MODEL_PATH", damaged)
    with pytest.raises(ModelError, match="damaged"):
        MediaPipeTracker()


def test_every_point_is_part_of_the_drawn_hand() -> None:
    assert {point for bone in BONES for point in bone} == set(range(POINTS_PER_HAND))


def test_sides_match_the_real_hand_in_a_mirrored_picture() -> None:
    assert real_side("Left") == "right"
    assert real_side("Right") == "left"
