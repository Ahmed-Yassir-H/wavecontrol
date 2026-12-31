import pytest

from wavecontrol.actions import (
    Action,
    Command,
    PracticeLog,
    RecordingPerformer,
    parse_action,
)


def test_the_list_of_actions_is_fixed() -> None:
    # Changing this list changes what the app may do, so it must be a deliberate decision.
    assert {action.value for action in Action} == {
        "next_slide",
        "previous_slide",
        "play_pause",
        "next_track",
        "previous_track",
        "volume",
        "pointer",
    }


@pytest.mark.parametrize("action", list(Action))
def test_saved_actions_can_be_read_back(action: Action) -> None:
    assert parse_action(action.value) is action


@pytest.mark.parametrize(
    "text", ["", "run_command", "delete_file", "NEXT_SLIDE", None, 3, ["volume"]]
)
def test_anything_else_is_refused(text: object) -> None:
    assert parse_action(text) is None


def test_fake_performer_only_writes_actions_down() -> None:
    fake = RecordingPerformer()
    fake.perform(Command(Action.NEXT_SLIDE))
    fake.perform(Command(Action.VOLUME, change=0.1))
    assert fake.actions == [Action.NEXT_SLIDE, Action.VOLUME]


def test_practice_log_shows_the_last_actions_in_words() -> None:
    log = PracticeLog(length=2)
    log.perform(Command(Action.PLAY_PAUSE))
    log.perform(Command(Action.NEXT_TRACK))
    log.perform(Command(Action.POINTER, position=(0.5, 0.5)))
    for _ in range(3):
        log.perform(Command(Action.VOLUME, change=0.05))
    assert log.lines == ("Next track", "Volume +15%")


def test_every_action_has_a_name_in_the_practice_log() -> None:
    for action in Action:
        PracticeLog().perform(Command(action))
