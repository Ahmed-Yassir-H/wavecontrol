"""Everyday movements, other people and technical trouble must not trigger anything."""

import math

import pytest

from made_up_hands import Shape, Stage, make_hand
from wavecontrol.actions import Action
from wavecontrol.main_hand import SMALLEST

FRAME_RATES = [15, 30]


@pytest.mark.parametrize("fps", FRAME_RATES)
@pytest.mark.parametrize("waves_per_second", [1, 1.5, 2, 3])
@pytest.mark.parametrize("width", [0.04, 0.08, 0.12])
def test_waving(fps: int, waves_per_second: float, width: float) -> None:
    stage = Stage(fps)
    stage.play(
        6,
        lambda t: (
            make_hand(
                "palm",
                0.5 + width * math.sin(2 * math.pi * waves_per_second * t),
                tilt=15 * math.sin(2 * math.pi * waves_per_second * t),
                shake=stage.shake,
            ),
        ),
    )
    assert stage.nothing_happened()


@pytest.mark.parametrize("fps", FRAME_RATES)
def test_waving_only_from_the_wrist(fps: int) -> None:
    stage = Stage(fps)
    stage.play(6, lambda t: (make_hand("palm", tilt=15 * math.sin(10 * t)),))
    assert stage.nothing_happened()


@pytest.mark.parametrize("fps", FRAME_RATES)
@pytest.mark.parametrize("shape", ["half", "cup", "edge"])
def test_a_resting_relaxed_hand(fps: int, shape: Shape) -> None:
    stage = Stage(fps)
    stage.hold(10, shape)
    assert stage.nothing_happened()


@pytest.mark.parametrize("fps", FRAME_RATES)
def test_a_very_wide_wave_after_a_rest_counts_at_most_once(fps: int) -> None:
    """Known limit: its first stroke looks exactly like a swipe."""
    stage = Stage(fps)
    stage.hold(0.5, "palm", 0.3)
    stage.play(4, lambda t: (make_hand("palm", 0.5 - 0.2 * math.cos(2 * math.pi * t)),))
    assert len(stage.fired) <= 1


@pytest.mark.parametrize("fps", FRAME_RATES)
def test_scratching_the_face(fps: int) -> None:
    stage = Stage(fps)
    stage.play(0.5, lambda t: (make_hand("half", 0.6 - 0.2 * t, 0.9 - 0.8 * t),))
    stage.play(
        5,
        lambda t: (
            make_hand(
                "half",
                0.5 + 0.01 * math.sin(25 * t),
                0.5 + 0.02 * math.sin(20 * t),
                shake=stage.shake,
            ),
        ),
    )
    stage.play(0.5, lambda t: (make_hand("edge", 0.5, 0.5 + 0.8 * t),))
    assert stage.nothing_happened()


@pytest.mark.parametrize("fps", FRAME_RATES)
def test_typing_with_two_hands(fps: int) -> None:
    stage = Stage(fps)
    stage.play(
        8,
        lambda t: (
            make_hand("half", 0.35 + 0.02 * math.sin(3 * t), 0.75, side="left", shake=stage.shake),
            make_hand("half", 0.65 + 0.03 * math.sin(2 * t), 0.75, shake=stage.shake),
        ),
    )
    assert stage.nothing_happened()


@pytest.mark.parametrize("fps", FRAME_RATES)
def test_drinking(fps: int) -> None:
    stage = Stage(fps)
    stage.hold(1, "cup", 0.6, 0.8)
    stage.play(1, lambda t: (make_hand("cup", 0.6 - 0.1 * t, 0.8 - 0.3 * t, tilt=20 * t),))
    stage.hold(3, "cup", 0.5, 0.5)
    stage.play(1, lambda t: (make_hand("cup", 0.5 + 0.1 * t, 0.5 + 0.3 * t),))
    assert stage.nothing_happened()


@pytest.mark.parametrize("fps", FRAME_RATES)
@pytest.mark.parametrize(
    ("start", "end"),
    [((-0.1, 0.5), (0.5, 0.5)), ((1.1, 0.5), (0.5, 0.5)), ((0.5, 1.2), (0.5, 0.5))],
)
@pytest.mark.parametrize("shape", ["palm", "half", "fist", "point"])
def test_hand_entering_quickly(
    fps: int,
    start: tuple[float, float],
    end: tuple[float, float],
    shape: Shape,
) -> None:
    stage = Stage(fps)
    stage.nothing(0.5)
    stage.play(
        0.3,
        lambda t: (
            make_hand(
                shape,
                start[0] + (end[0] - start[0]) * t / 0.3,
                start[1] + (end[1] - start[1]) * t / 0.3,
            ),
        ),
    )
    stage.nothing(1)
    assert stage.nothing_happened()


@pytest.mark.parametrize("fps", FRAME_RATES)
def test_hand_leaving_downwards(fps: int) -> None:
    stage = Stage(fps)
    stage.hold(0.6, "palm")
    stage.play(0.4, lambda t: (make_hand("palm", 0.5 + 0.3 * t, 0.5 + 1.8 * t),))
    stage.nothing(1)
    assert stage.nothing_happened()


def test_shape_that_flickers_never_fires() -> None:
    stage = Stage()
    for _ in range(20):
        stage.hold(0.3, "palm")
        stage.hold(0.3, "half")
    assert stage.nothing_happened()


def test_one_wrong_picture_does_nothing() -> None:
    stage = Stage()
    stage.hold(1, "half")
    for shape in ("palm", "fist", "point", "pinch"):
        stage.play(1 / 30, lambda _, s=shape: (make_hand(s),))  # type: ignore[misc]
        stage.hold(0.5, "half")
    assert stage.nothing_happened()


def test_no_hand() -> None:
    stage = Stage()
    stage.nothing(10)
    assert stage.nothing_happened()


def test_a_second_hand_is_ignored() -> None:
    stage = Stage()
    stage.hold(0.1, "half", 0.3, 0.6)  # This hand is there first.
    stage.play(
        3,
        lambda t: (
            make_hand("half", 0.3, 0.6),
            make_hand("fist" if t < 1.5 else "palm", 0.8, 0.5, side="left"),
        ),
    )
    assert stage.nothing_happened()


def test_the_order_of_the_hands_does_not_matter() -> None:
    stage = Stage()

    def hands(t: float) -> tuple:  # type: ignore[type-arg]
        pair = (make_hand("palm", 0.3), make_hand("half", 0.8, side="left"))
        return pair if round(t * 30) % 2 else pair[::-1]

    stage.hold(0.1, "palm", 0.3)
    stage.play(1.5, hands)
    assert stage.fired == [Action.PLAY_PAUSE]


def test_another_hand_does_not_finish_the_first_ones_hold() -> None:
    stage = Stage()
    stage.hold(0.8, "palm", 0.2)
    stage.hold(0.8, "palm", 0.8)
    assert stage.fired == []


def test_someone_far_away_is_ignored() -> None:
    stage = Stage()
    stage.play(3, lambda _: (make_hand("palm", size=SMALLEST * 0.8),))
    assert stage.nothing_happened()


def test_five_pictures_per_second_is_slow_but_safe() -> None:
    stage = Stage(fps=5)
    stage.hold(1.6, "palm")
    assert stage.fired == [Action.PLAY_PAUSE]
    calm = Stage(fps=5)
    calm.play(10, lambda t: (make_hand("palm", 0.5 + 0.08 * math.sin(9 * t)),))
    assert calm.nothing_happened()


def test_a_frozen_camera_does_not_finish_a_hold() -> None:
    stage = Stage()
    stage.hold(0.5, "palm")
    stage.time += 3  # No pictures arrive for 3 seconds.
    stage.hold(0.5, "palm")
    assert stage.fired == []


def test_hand_lost_for_two_pictures_does_not_restart_a_hold() -> None:
    stage = Stage()
    stage.hold(0.6, "palm")
    stage.nothing(2 / 30)
    stage.hold(0.6, "palm")
    assert stage.fired == [Action.PLAY_PAUSE]
