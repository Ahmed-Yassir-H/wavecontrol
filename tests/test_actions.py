import pytest

from wavecontrol.actions import Action, RecordingPerformer, parse_action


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
    fake.perform(Action.NEXT_SLIDE)
    fake.perform(Action.VOLUME)
    assert fake.performed == [Action.NEXT_SLIDE, Action.VOLUME]
