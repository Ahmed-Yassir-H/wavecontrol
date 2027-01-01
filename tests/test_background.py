import pytest
from PySide6.QtCore import Qt
from pytestqt.qtbot import QtBot

from fakes import FakeCamera, FakeTracker, make_engine
from made_up_hands import Shape, make_hand
from wavecontrol.actions import Action, ActionLog, Command
from wavecontrol.control import Controller, Mode
from wavecontrol.engine import Engine, State
from wavecontrol.tracking import Hand
from wavecontrol.ui.background import Background
from wavecontrol.ui.main_window import MainWindow
from wavecontrol.ui.theme import GREY, RED
from wavecontrol.ui.words import status_line


def slow_camera() -> FakeCamera:
    return FakeCamera(seconds_per_picture=0.02)


def show_background(engine: Engine, log: ActionLog | None = None) -> Background:
    background = Background(engine, log or ActionLog())
    background.start()
    return background


@pytest.mark.parametrize("mode", list(Mode))
@pytest.mark.parametrize("enabled", [True, False])
@pytest.mark.parametrize("state", list(State))
def test_status_line_always_tells_the_truth_about_the_camera(
    state: State, mode: Mode, enabled: bool
) -> None:
    text = status_line(state, mode, enabled)
    assert text.startswith("Camera")
    assert ("Camera off" in text) == (state is State.OFF)
    assert ("Camera on" in text) == (state is State.ON)


def test_pill_and_tray_follow_the_camera(qtbot: QtBot) -> None:
    engine = make_engine(slow_camera())
    background = show_background(engine)
    assert background.pill.text() == "Camera off"
    engine.start()
    qtbot.waitUntil(lambda: background.pill.text() == "Camera on, Slides")
    assert background.tray.toolTip() == "WaveControl: Camera on, Slides"
    background.modes[Mode.MUSIC].trigger()
    qtbot.waitUntil(lambda: background.pill.text() == "Camera on, Music")
    engine.stop()
    qtbot.waitUntil(lambda: background.pill.text() == "Camera off")
    background.close()


def test_pill_is_readable_and_red_while_the_camera_is_on(qtbot: QtBot) -> None:
    engine = make_engine(slow_camera())
    background = show_background(engine)

    def colour() -> str:
        picture = background.pill.grab().toImage()
        return picture.pixelColor(8, picture.height() // 2).name()

    assert colour() == GREY.lower()
    engine.start()
    qtbot.waitUntil(lambda: background.pill.text() == "Camera on, Slides")
    assert colour() == RED.lower()
    engine.stop()
    background.close()


def test_pill_shows_that_a_fist_turned_the_gestures_off(qtbot: QtBot) -> None:
    engine = make_engine(slow_camera(), FakeTracker((make_hand("fist"),)))
    background = show_background(engine)
    engine.start()
    qtbot.waitUntil(lambda: background.pill.text() == "Camera on, gestures off")
    engine.stop()
    background.close()


def test_pill_shows_the_last_action_for_a_moment(qtbot: QtBot) -> None:
    log, engine = ActionLog(), make_engine(slow_camera())
    background = show_background(engine, log)
    engine.start()
    qtbot.waitUntil(lambda: background.pill.text() == "Camera on, Slides")
    log.perform(Command(Action.NEXT_SLIDE))
    qtbot.waitUntil(lambda: "Next slide" in background.pill.text())
    qtbot.waitUntil(lambda: background.pill.text() == "Camera on, Slides")
    engine.stop()
    background.close()


def test_pill_shows_at_once_that_a_held_gesture_was_noticed(qtbot: QtBot) -> None:
    engine = make_engine(slow_camera(), FakeTracker((make_hand("palm"),)))
    background = show_background(engine)
    engine.start()
    qtbot.waitUntil(lambda: "Open palm: keep holding" in background.pill.text())
    assert engine.latest is not None
    assert engine.latest.status.fired is None
    engine.stop()
    background.close()


@pytest.mark.parametrize("shape", ["pinch", "point", "half"])
def test_pill_stays_calm_for_other_hands(qtbot: QtBot, shape: Shape) -> None:
    engine = make_engine(slow_camera(), FakeTracker((make_hand(shape),)))
    background = show_background(engine)
    engine.start()
    qtbot.waitUntil(lambda: background.pill.text() == "Camera on, Slides")
    for _ in range(20):
        qtbot.wait(30)
        assert "keep holding" not in background.pill.text()
    engine.stop()
    background.close()


def test_pill_asks_for_light_when_the_camera_is_slow(qtbot: QtBot) -> None:
    engine = make_engine(FakeCamera(seconds_per_picture=0.06))
    background = show_background(engine)
    engine.start()
    qtbot.waitUntil(lambda: "add light" in background.pill.text())
    engine.stop()
    background.close()


def test_tray_menu_turns_the_camera_on_and_off(qtbot: QtBot) -> None:
    camera = slow_camera()
    engine = make_engine(camera)
    background = show_background(engine)
    background.camera.trigger()
    qtbot.waitUntil(lambda: engine.state is State.ON)
    qtbot.waitUntil(lambda: background.camera.text() == "Turn camera off")
    background.camera.trigger()
    qtbot.waitUntil(lambda: engine.state is State.OFF)
    assert camera.released == 1
    background.modes[Mode.OFF].trigger()
    background.refresh()
    assert not background.camera.isEnabled()
    background.close()


def test_laser_follows_the_finger_and_disappears_with_the_camera(qtbot: QtBot) -> None:
    engine = make_engine(slow_camera(), FakeTracker((make_hand("point"),)))
    background = show_background(engine)
    assert not background.laser.isVisible()
    engine.start()
    qtbot.waitUntil(background.laser.isVisible)
    background.laser.grab()
    engine.request_stop()
    qtbot.waitUntil(lambda: not background.laser.isVisible())
    engine.stop()
    background.close()


def test_floating_windows_never_take_clicks_or_the_keyboard(qtbot: QtBot) -> None:
    background = show_background(make_engine(slow_camera()))
    for window in (background.pill, background.laser):
        flags = window.windowFlags()
        assert flags & Qt.WindowType.WindowTransparentForInput
        assert flags & Qt.WindowType.WindowDoesNotAcceptFocus
        assert flags & Qt.WindowType.WindowStaysOnTopHint
        assert window.testAttribute(Qt.WidgetAttribute.WA_ShowWithoutActivating)
    background.close()


@pytest.mark.parametrize("hidden", [False, True])
def test_hidden_window_keeps_working_and_closing_releases_the_camera(
    qtbot: QtBot, hidden: bool
) -> None:
    log, camera = ActionLog(), slow_camera()
    hands: tuple[Hand, ...] = (make_hand("palm"),)
    engine = make_engine(camera, FakeTracker(hands), Controller(log))
    window = MainWindow(engine, log)
    qtbot.addWidget(window)
    window.show()
    window.button.click()
    qtbot.waitUntil(lambda: engine.state is State.ON)
    if hidden:
        window.hide()
        assert engine.state is State.ON
        assert camera.released == 0
    qtbot.waitUntil(lambda: log.lines == ("Play/pause",))
    with qtbot.waitSignal(window.closed):
        window.close()
    assert camera.released == 1
    assert engine.state is State.OFF


def test_mode_changed_in_the_tray_shows_in_the_window(qtbot: QtBot) -> None:
    engine = make_engine(slow_camera())
    window = MainWindow(engine, ActionLog())
    qtbot.addWidget(window)
    engine.set_mode(Mode.MUSIC)
    qtbot.waitUntil(lambda: window.mode.currentData() == Mode.MUSIC)
    assert engine.controller.mode is Mode.MUSIC
