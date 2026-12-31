"""Real actions, on a pretend computer."""

import threading
import time

import pytest

from fakes import wait_until
from wavecontrol import desktop
from wavecontrol.actions import Action, ActionLog, Command
from wavecontrol.desktop import ActionRunner, DesktopActions, Key


class FakeSystem:
    def __init__(self, front: str = "powerpnt.exe") -> None:
        self.front = front
        self.modifier = False
        self.volume = 0.5
        self.pressed: list[Key] = []
        self.accepts_keys = True

    def app_in_front(self) -> str:
        return self.front

    def is_modifier_held(self) -> bool:
        return self.modifier

    def press(self, key: Key) -> bool:
        if self.accepts_keys:
            self.pressed.append(key)
        return self.accepts_keys

    def get_volume(self) -> float:
        return self.volume

    def set_volume(self, volume: float) -> None:
        self.volume = volume


KEYS = {
    Action.NEXT_SLIDE: Key.PAGE_DOWN,
    Action.PREVIOUS_SLIDE: Key.PAGE_UP,
    Action.PLAY_PAUSE: Key.PLAY_PAUSE,
    Action.NEXT_TRACK: Key.NEXT_TRACK,
    Action.PREVIOUS_TRACK: Key.PREVIOUS_TRACK,
}


def test_the_list_of_keys_is_fixed() -> None:
    # Changing this list changes what the app can press, so it must be a deliberate decision.
    assert {key.name: key.value for key in Key} == {
        "PAGE_UP": 0x21,
        "PAGE_DOWN": 0x22,
        "NEXT_TRACK": 0xB0,
        "PREVIOUS_TRACK": 0xB1,
        "PLAY_PAUSE": 0xB3,
    }


@pytest.mark.parametrize(("action", "key"), KEYS.items())
def test_each_action_presses_its_own_key_once(action: Action, key: Key) -> None:
    system = FakeSystem()
    assert DesktopActions(system).perform(Command(action)) is None
    assert system.pressed == [key]
    assert system.volume == 0.5


@pytest.mark.parametrize("front", ["notepad.exe", "winword.exe", "explorer.exe", ""])
def test_slide_keys_are_not_sent_to_other_apps(front: str) -> None:
    system = FakeSystem(front)
    for action in (Action.NEXT_SLIDE, Action.PREVIOUS_SLIDE):
        assert DesktopActions(system).perform(Command(action)) == "click on your slides first"
    assert system.pressed == []


def test_media_keys_work_while_any_app_is_in_front() -> None:
    system = FakeSystem("notepad.exe")
    assert DesktopActions(system).perform(Command(Action.PLAY_PAUSE)) is None
    assert system.pressed == [Key.PLAY_PAUSE]


@pytest.mark.parametrize("action", KEYS)
def test_no_key_is_pressed_while_ctrl_or_alt_is_held(action: Action) -> None:
    system = FakeSystem()
    system.modifier = True
    assert DesktopActions(system).perform(Command(action))
    assert system.pressed == []


def test_a_refused_key_is_reported() -> None:
    system = FakeSystem()
    system.accepts_keys = False
    assert DesktopActions(system).perform(Command(Action.PLAY_PAUSE))


@pytest.mark.parametrize(
    ("start", "change", "end"), [(0.5, 0.1, 0.6), (0.5, -0.1, 0.4), (0.98, 0.1, 1), (0.03, -0.1, 0)]
)
def test_volume_changes_and_stays_between_0_and_100(
    start: float, change: float, end: float
) -> None:
    system = FakeSystem()
    system.volume = start
    DesktopActions(system).perform(Command(Action.VOLUME, change=change))
    assert system.volume == pytest.approx(end)
    assert system.pressed == []


def test_pointer_does_nothing_to_the_computer() -> None:
    system = FakeSystem()
    DesktopActions(system).perform(Command(Action.POINTER, position=(0.5, 0.5)))
    assert system.pressed == []


def test_runner_performs_on_its_own_thread_and_reports() -> None:
    system, log = FakeSystem("notepad.exe"), ActionLog()
    threads: list[str] = []

    def make() -> DesktopActions:
        threads.append(threading.current_thread().name)
        return DesktopActions(system)

    runner = ActionRunner(make, log.report)
    runner.perform(Command(Action.PLAY_PAUSE))
    runner.perform(Command(Action.NEXT_SLIDE))
    wait_until(lambda: log.count == 2)
    runner.close()
    assert threads == ["actions"]
    assert system.pressed == [Key.PLAY_PAUSE]
    assert log.lines == ("Play/pause", "Next slide not done: click on your slides first")


def test_practice_never_touches_the_computer() -> None:
    made, log = [], ActionLog()

    def make() -> DesktopActions:
        made.append(1)
        return DesktopActions(FakeSystem())

    runner = ActionRunner(make, log.report, practice=True)
    for action in Action:
        runner.perform(Command(action, change=0.1))
    runner.close()
    assert made == []
    assert log.count == len(Action) - 1  # All except the pointer.


def test_actions_that_waited_too_long_are_dropped(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(desktop, "TOO_OLD", 0.05)
    busy = threading.Event()

    class Slow(FakeSystem):
        def press(self, key: Key) -> bool:
            busy.wait(5)
            return super().press(key)

    system, log = Slow(), ActionLog()
    runner = ActionRunner(lambda: DesktopActions(system), log.report)
    for _ in range(5):
        runner.perform(Command(Action.NEXT_SLIDE))
    time.sleep(0.15)
    busy.set()
    wait_until(lambda: log.count == 1)
    runner.close()
    assert system.pressed == [Key.PAGE_DOWN]


def test_forget_drops_waiting_actions() -> None:
    busy, started = threading.Event(), threading.Event()

    class Slow(FakeSystem):
        def press(self, key: Key) -> bool:
            started.set()
            busy.wait(5)
            return super().press(key)

    system, log = Slow(), ActionLog()
    runner = ActionRunner(lambda: DesktopActions(system), log.report)
    runner.perform(Command(Action.NEXT_SLIDE))
    started.wait(5)
    runner.perform(Command(Action.NEXT_SLIDE))
    runner.forget()
    busy.set()
    runner.close()
    assert len(system.pressed) == 1


def test_a_failing_action_is_reported_and_the_next_one_works() -> None:
    systems = [FakeSystem(), FakeSystem()]
    waiting = list(systems)

    class Broken(DesktopActions):
        def perform(self, command: Command) -> str | None:
            raise OSError("speakers are gone")

    def make() -> DesktopActions:
        system = waiting.pop(0)
        return Broken(system) if system is systems[0] else DesktopActions(system)

    log = ActionLog()
    runner = ActionRunner(make, log.report)
    runner.perform(Command(Action.VOLUME, change=0.1))
    runner.perform(Command(Action.PLAY_PAUSE))
    wait_until(lambda: log.count == 2)
    runner.close()
    assert log.lines == ("Change volume not done: it did not work this time", "Play/pause")
    assert systems[1].pressed == [Key.PLAY_PAUSE]
