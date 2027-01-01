"""Every gesture, hold time, cooldown and mode, with made-up hands and fake actions."""

import math

import pytest

from made_up_hands import Shape, Stage, make_hand
from wavecontrol.actions import Action
from wavecontrol.control import Limits, Mode
from wavecontrol.gestures import Gesture
from wavecontrol.swipes import SwipeRules

FRAME_RATES = [10, 15, 30, 60]


@pytest.mark.parametrize("fps", FRAME_RATES)
@pytest.mark.parametrize(
    ("mode", "start", "end", "action"),
    [
        (Mode.SLIDES, 0.35, 0.7, Action.NEXT_SLIDE),
        (Mode.SLIDES, 0.7, 0.35, Action.PREVIOUS_SLIDE),
        (Mode.MUSIC, 0.35, 0.7, Action.NEXT_TRACK),
        (Mode.MUSIC, 0.7, 0.35, Action.PREVIOUS_TRACK),
    ],
)
def test_swipe(fps: int, mode: Mode, start: float, end: float, action: Action) -> None:
    stage = Stage(fps, mode)
    stage.swipe(start, end)
    assert stage.fired == [action]


def test_swipe_works_when_the_blurred_hand_is_lost_for_a_moment() -> None:
    stage = Stage(fps=30)
    stage.hold(0.4, "palm", 0.3)
    stage.play(0.4, lambda t: () if 0.1 < t < 0.25 else (make_hand("palm", 0.3 + 0.4 * t / 0.4),))
    assert stage.fired == [Action.NEXT_SLIDE]


@pytest.mark.parametrize("fps", [15, 30])
def test_swipe_counts_when_the_fast_hand_vanishes(fps: int) -> None:
    """In poor light a fast hand is too blurred to find until it stops."""
    stage = Stage(fps)
    stage.hold(0.4, "palm", 0.35)
    stage.play(0.2, lambda t: (make_hand("palm", 0.35 + 0.9 * t),))
    stage.nothing(0.5)
    assert stage.fired == [Action.NEXT_SLIDE]


@pytest.mark.parametrize("fps", [15, 30])
def test_raising_the_hand_and_swiping_in_one_movement(fps: int) -> None:
    stage = Stage(fps)
    stage.play(0.4, lambda t: (make_hand("palm", 0.35, 0.8 - 0.75 * t),))
    stage.play(0.4, lambda t: (make_hand("palm", 0.35 + 0.9 * t, 0.5),))
    assert stage.fired == [Action.NEXT_SLIDE]


@pytest.mark.parametrize("fps", [15, 30])
@pytest.mark.parametrize(("side", "action"), [(1, Action.NEXT_SLIDE), (-1, Action.PREVIOUS_SLIDE)])
def test_raising_the_hand_and_swiping_in_one_curve(fps: int, side: int, action: Action) -> None:
    """The hand drifts sideways while it rises, and never rests."""
    stage = Stage(fps)
    start = 0.5 - side * 0.22

    def curve(t: float) -> tuple[float, float]:
        rise, swipe = min(t, 0.25), max(0.0, t - 0.2)
        return start + side * (0.12 * rise + 1.1 * swipe), 0.75 - 0.9 * rise

    stage.play(0.55, lambda t: (make_hand("palm", *curve(t)),))
    assert stage.fired == [action]


def test_moving_back_counts_after_a_clear_rest() -> None:
    stage = Stage()
    stage.swipe(0.35, 0.7)
    stage.hold(1, "palm", 0.7)
    stage.swipe(0.7, 0.35, rest=0.3)
    assert stage.fired == [Action.NEXT_SLIDE, Action.PREVIOUS_SLIDE]


@pytest.mark.parametrize("fps", [15, 30])
def test_big_swipes_with_the_hand_always_in_view(fps: int) -> None:
    """Swipe right, bring the hand back, and swipe right again, without lowering it."""
    stage = Stage(fps)

    def x(t: float) -> float:
        t %= 1.8
        if t < 0.35:
            return 0.3 + 0.45 * t / 0.35
        if t < 0.65:
            return 0.75
        return max(0.3, 0.75 - 0.45 * (t - 0.65) / 0.7)

    stage.hold(0.5, "palm", 0.3)
    stage.play(5.3, lambda t: (make_hand("palm", x(t)),))
    assert stage.fired == [Action.NEXT_SLIDE] * 3


def test_a_resting_hand_that_vanishes_is_not_a_swipe() -> None:
    stage = Stage()
    stage.hold(0.6, "palm")
    stage.nothing(1)
    assert stage.nothing_happened()


def test_moving_back_after_a_swipe_is_ignored() -> None:
    stage = Stage()
    stage.swipe(0.35, 0.7)
    stage.swipe(0.7, 0.35, rest=0.3)
    stage.hold(0.5, "palm", 0.35)
    assert stage.fired == [Action.NEXT_SLIDE]


def test_two_swipes_the_same_way() -> None:
    stage = Stage()
    for _ in range(2):
        stage.swipe(0.35, 0.7)
        stage.nothing(1.2)
    assert stage.fired == [Action.NEXT_SLIDE] * 2


def test_swipe_cooldown() -> None:
    stage = Stage()
    stage.swipe(0.35, 0.7)
    stage.nothing(0.35)
    stage.swipe(0.35, 0.7, rest=0.3)  # Too soon after the first one.
    assert stage.fired == [Action.NEXT_SLIDE]


@pytest.mark.parametrize("shape", ["fist", "point", "half"])
def test_a_swipe_needs_an_open_hand(shape: Shape) -> None:
    stage = Stage()
    stage.hold(0.4, shape, 0.35)
    stage.play(0.35, lambda t: (make_hand(shape, 0.35 + t),))
    assert stage.fired == []


def test_slow_and_vertical_movement_are_not_swipes() -> None:
    slow = Stage()
    slow.swipe(0.3, 0.7, seconds=2.5)
    assert slow.fired == []
    vertical = Stage()
    vertical.hold(0.4, "palm", 0.5, 0.35)
    vertical.play(0.35, lambda t: (make_hand("palm", 0.5, 0.35 + t),))
    assert vertical.fired == []


@pytest.mark.parametrize("fps", FRAME_RATES)
@pytest.mark.parametrize("mode", [Mode.SLIDES, Mode.MUSIC])
def test_open_palm_fires_once_after_the_hold_time(fps: int, mode: Mode) -> None:
    stage = Stage(fps, mode)
    stage.hold(1.3, "palm")
    assert stage.fired == []
    stage.hold(0.5, "palm")
    assert stage.fired == [Action.PLAY_PAUSE]
    stage.hold(5, "palm")
    assert stage.fired == [Action.PLAY_PAUSE], "it must not repeat while held"


def test_open_palm_can_fire_again_after_lowering_the_hand() -> None:
    stage = Stage()
    for _ in range(2):
        stage.hold(1.8, "palm")
        stage.nothing(1.1)
    assert stage.fired == [Action.PLAY_PAUSE] * 2


@pytest.mark.parametrize("fps", FRAME_RATES)
@pytest.mark.parametrize("shape", ["palm", "fist"])
def test_a_hand_that_was_already_in_view_must_hold_longer(fps: int, shape: Shape) -> None:
    """Resting hands often look like a palm or a fist, so a raised hand is trusted more."""
    stage = Stage(fps)
    stage.hold(2, "half")
    stage.hold(2.2, shape)
    assert stage.nothing_happened()
    stage.hold(1.2, shape)
    assert len(stage.fired) + stage.switched == 1


@pytest.mark.parametrize("shape", ["palm", "fist"])
def test_a_resting_hand_that_was_lost_for_a_moment_was_not_raised(shape: Shape) -> None:
    stage = Stage()
    stage.hold(2, "half")
    stage.nothing(0.7)  # The camera often loses a resting hand like this.
    stage.hold(2.2, shape)
    assert stage.nothing_happened()


def test_a_hand_that_was_lowered_quickly_counts_as_raised() -> None:
    """It disappears at the bottom of the picture, and not in the middle."""
    stage = Stage()
    stage.hold(2, "half")
    stage.play(0.3, lambda t: (make_hand("half", 0.5, 0.5 + 1.3 * t),))
    stage.nothing(0.5)
    stage.play(0.3, lambda t: (make_hand("fist", 0.5, 0.85 - 1.1 * t),))
    assert not stage.hold(1.3, "fist").enabled


@pytest.mark.parametrize("shape", ["palm", "fist"])
def test_the_shape_may_be_formed_after_the_hand_is_raised(shape: Shape) -> None:
    stage = Stage()
    stage.hold(1, "half")
    stage.hold(1.8, shape)
    assert len(stage.fired) + stage.switched == 1


def test_a_palm_that_moves_first_still_counts_as_raised() -> None:
    stage = Stage()
    stage.play(0.6, lambda t: (make_hand("palm", 0.5, 0.8 - 0.5 * t),))
    stage.hold(1.8, "palm")
    assert stage.fired == [Action.PLAY_PAUSE]


def test_open_palm_cooldown() -> None:
    stage = Stage(limits=Limits(palm_hold=0.3, palm_cooldown=3))
    stage.hold(0.5, "palm")
    stage.nothing(1.1)
    stage.hold(0.6, "palm")
    assert stage.fired == [Action.PLAY_PAUSE]


def test_open_palm_must_be_still() -> None:
    stage = Stage()
    stage.play(3, lambda t: (make_hand("palm", 0.3 + 0.1 * t),))
    assert stage.fired == []


def test_resting_after_a_swipe_is_not_play_pause() -> None:
    stage = Stage()
    stage.swipe(0.35, 0.7)
    stage.hold(4, "palm", 0.7)
    assert stage.fired == [Action.NEXT_SLIDE]


@pytest.mark.parametrize("fps", FRAME_RATES)
def test_fist_turns_everything_off_and_on(fps: int) -> None:
    stage = Stage(fps)
    status = stage.hold(1.4, "fist")
    assert stage.switched == 1
    assert not status.enabled
    stage.hold(5, "fist")
    assert stage.switched == 1, "it must not switch back while held"

    stage.hold(2, "palm")
    stage.swipe(0.35, 0.7)
    stage.hold(1, "pinch")
    stage.play(1, lambda t: (make_hand("pinch", 0.5, 0.6 - 0.2 * t),))
    stage.hold(1, "point")
    assert stage.fake.commands == [], "nothing may happen while gestures are off"

    stage.nothing(1.1)
    assert stage.hold(1.4, "fist").enabled
    stage.nothing(1.1)
    stage.hold(1.8, "palm")
    assert stage.fired == [Action.PLAY_PAUSE]


def test_fist_cooldown() -> None:
    stage = Stage(limits=Limits(fist_cooldown=5))
    stage.hold(1.2, "fist")
    stage.nothing(1.1)
    stage.hold(1.5, "fist")
    assert stage.switched == 1


@pytest.mark.parametrize("fps", FRAME_RATES)
@pytest.mark.parametrize(("direction", "sign"), [(-1, 1), (1, -1)])
def test_pinch_changes_the_volume(fps: int, direction: int, sign: int) -> None:
    stage = Stage(fps)
    stage.hold(0.6, "pinch")
    assert stage.volume == 0, "holding still changes nothing"
    # Two palms in two seconds, at 20% per palm. The first 0.3 palms only start the change.
    stage.play(2, lambda t: (make_hand("pinch", 0.5, 0.5 + direction * 0.22 * t),))
    stage.hold(0.5, "pinch", 0.5, 0.5 + direction * 0.44)
    assert stage.volume == pytest.approx(sign * 0.34, abs=0.04)
    assert stage.fired == []


def test_a_resting_pinch_that_drifts_does_not_change_the_volume() -> None:
    stage = Stage()
    stage.play(8, lambda t: (make_hand("pinch", 0.5, 0.5 + 0.05 * math.sin(t)),))
    assert stage.volume == 0


def test_a_short_pinch_does_nothing() -> None:
    stage = Stage()
    stage.play(0.25, lambda t: (make_hand("pinch", 0.5, 0.5 - t),))
    stage.hold(0.5, "half")
    assert stage.nothing_happened()


def test_volume_cannot_jump() -> None:
    stage = Stage()
    stage.hold(0.6, "pinch", 0.5, 0.75)
    stage.play(0.2, lambda t: (make_hand("pinch", 0.5, 0.75 - 2.5 * t),))
    assert 0 < stage.volume <= 0.2 * 0.5 + 0.03


def test_letting_go_of_a_pinch_stops_the_volume() -> None:
    stage = Stage()
    stage.hold(0.6, "pinch")
    stage.play(1, lambda t: (make_hand("half", 0.5, 0.5 - 0.2 * t),))
    assert abs(stage.volume) <= 0.04


def test_pointer_follows_the_finger_and_hides() -> None:
    stage = Stage()
    assert stage.hold(0.2, "point").pointer is None
    left = stage.hold(1, "point", 0.35).pointer
    stage.play(1, lambda t: (make_hand("point", 0.35 + 0.3 * t),))
    right = stage.hold(0.5, "point", 0.65).pointer
    assert left is not None
    assert right is not None
    assert right[0] > left[0] + 0.3
    assert stage.hold(0.5, "half", 0.65).pointer is None
    assert stage.fake.commands[-1].action is Action.POINTER
    assert stage.fake.commands[-1].position is None


def test_pointer_always_stays_on_the_screen() -> None:
    stage = Stage()
    for x, y in [(0.2, 0.4), (0.8, 0.4), (0.5, 0.75)]:
        stage.hold(1, "point", x, y)
    places = [c.position for c in stage.fake.commands if c.position]
    assert places
    assert all(0 <= value <= 1 for place in places for value in place)


def test_pointer_is_hidden_when_the_hand_leaves_or_the_camera_stops() -> None:
    for stop in ("leave", "reset"):
        stage = Stage()
        stage.hold(1, "point")
        if stop == "leave":
            stage.nothing(0.5)
        else:
            stage.controller.reset()
        assert stage.fake.commands[-1].position is None


def test_music_mode_has_no_pointer() -> None:
    stage = Stage(mode=Mode.MUSIC)
    stage.hold(2, "point")
    assert stage.nothing_happened()


def test_off_mode_does_nothing_at_all() -> None:
    stage = Stage(mode=Mode.OFF)
    for shape in ("palm", "fist", "point", "pinch"):
        stage.hold(2, shape)
    stage.swipe(0.35, 0.7)
    assert stage.nothing_happened()


def test_changing_the_mode_forgets_a_half_finished_hold() -> None:
    stage = Stage(mode=Mode.SLIDES)
    stage.hold(0.8, "palm")
    stage.controller.mode = Mode.MUSIC
    stage.hold(1.2, "palm")
    assert stage.fired == []
    stage.hold(0.6, "palm")
    assert stage.fired == [Action.PLAY_PAUSE]


def test_different_actions_need_a_short_break() -> None:
    limits = Limits(palm_hold=0.2, palm_hold_in_view=0.2, between_actions=2, palm_after_swipe=0)
    stage = Stage(limits=limits)
    stage.swipe(0.35, 0.7, rest=0.25)
    first = len(stage.fired)
    stage.hold(0.4, "half", 0.7)
    stage.hold(0.6, "palm", 0.7)
    assert len(stage.fired) == first


def test_confidence_limit() -> None:
    strict = Stage(limits=Limits(confidence=1.01))
    for shape in ("palm", "fist", "pinch", "point"):
        strict.hold(2, shape)
    assert strict.nothing_happened()


@pytest.mark.parametrize(("palm_hold", "count"), [(0.5, 1), (3.0, 0)])
def test_hold_time_can_be_changed(palm_hold: float, count: int) -> None:
    stage = Stage(limits=Limits(palm_hold=palm_hold))
    stage.hold(1, "palm")
    assert len(stage.fired) == count


@pytest.mark.parametrize(("distance", "count"), [(0.8, 1), (4.0, 0)])
def test_swipe_distance_can_be_changed(distance: float, count: int) -> None:
    stage = Stage(limits=Limits(swipes=SwipeRules(distance=distance)))
    stage.swipe(0.35, 0.65)
    assert len(stage.fired) == count


def test_status_shows_gesture_confidence_and_progress() -> None:
    stage = Stage()
    status = stage.hold(0.8, "palm")
    assert status.gesture is Gesture.OPEN_PALM
    assert status.confidence > 0.8
    assert 0.3 < status.hold < 0.6
