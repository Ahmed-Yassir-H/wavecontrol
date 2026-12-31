from PySide6.QtCore import Qt
from pytestqt.qtbot import QtBot

from fakes import FakeCamera, FakeTracker, fake_controller, hand, make_engine
from made_up_hands import make_hand
from wavecontrol.actions import ActionLog
from wavecontrol.camera import Camera, CameraError
from wavecontrol.control import Controller, Mode
from wavecontrol.engine import Engine
from wavecontrol.ui.main_window import MainWindow


def open_window(qtbot: QtBot, engine: Engine, practice: ActionLog | None = None) -> MainWindow:
    window = MainWindow(engine, practice or ActionLog())
    qtbot.addWidget(window)
    window.show()
    return window


def click(qtbot: QtBot, window: MainWindow) -> None:
    qtbot.mouseClick(window.button, Qt.MouseButton.LeftButton)  # type: ignore[no-untyped-call]


def test_starts_with_the_camera_off(qtbot: QtBot) -> None:
    camera = FakeCamera()
    window = open_window(qtbot, make_engine(camera))
    qtbot.wait(50)
    assert window.camera_status.text() == "Camera off"
    assert window.preview.result is None
    assert camera.pictures == 0


def test_button_turns_the_camera_on_and_off(qtbot: QtBot) -> None:
    camera = FakeCamera()
    window = open_window(qtbot, make_engine(camera, FakeTracker((hand(0.3), hand(0.7)))))
    click(qtbot, window)
    qtbot.waitUntil(lambda: window.preview.result is not None)
    window.grab()  # Draws the picture and both hands.
    assert window.camera_status.text() == "Camera on"
    assert "2 hands" in window.details.text()

    click(qtbot, window)
    qtbot.waitUntil(lambda: window.camera_status.text() == "Camera off")
    assert camera.released == 1
    assert window.preview.result is None


def test_closing_the_window_releases_the_camera(qtbot: QtBot) -> None:
    camera = FakeCamera()
    window = open_window(qtbot, make_engine(camera))
    click(qtbot, window)
    qtbot.waitUntil(lambda: window.preview.result is not None)
    window.close()
    assert camera.released == 1


def test_camera_problem_is_shown_and_can_be_retried(qtbot: QtBot) -> None:
    camera = FakeCamera()
    problems = [CameraError("Close other apps")]

    def open_camera() -> Camera:
        if problems:
            raise problems.pop()
        return camera

    window = open_window(qtbot, Engine(open_camera, FakeTracker, fake_controller()))
    click(qtbot, window)
    qtbot.waitUntil(lambda: window.preview.message == "Close other apps")
    # The message appears first. "Camera off" follows once everything has been released.
    qtbot.waitUntil(lambda: window.camera_status.text() == "Camera off")
    click(qtbot, window)
    qtbot.waitUntil(lambda: window.preview.result is not None)
    window.close()


def test_poor_light_gives_advice(qtbot: QtBot) -> None:
    window = open_window(qtbot, make_engine(FakeCamera(brightness=10)))
    click(qtbot, window)
    qtbot.waitUntil(lambda: "dark" in window.details.text())
    window.close()


def test_window_stays_responsive_while_tracking_is_slow(qtbot: QtBot) -> None:
    window = open_window(qtbot, make_engine(FakeCamera(), FakeTracker(seconds=0.5)))
    click(qtbot, window)
    ticks: list[int] = []
    window._timer.timeout.connect(lambda: ticks.append(1))
    qtbot.wait(400)
    assert len(ticks) >= 10
    window.close()


def test_gesture_confidence_and_practice_action_are_shown(qtbot: QtBot) -> None:
    practice = ActionLog()
    tracker = FakeTracker((make_hand("palm"),))
    camera = FakeCamera(seconds_per_picture=0.02)
    window = open_window(qtbot, make_engine(camera, tracker, Controller(practice)), practice)
    click(qtbot, window)
    qtbot.waitUntil(lambda: "Open palm" in window.gesture.text())
    assert "% sure" in window.gesture.text()
    qtbot.waitUntil(lambda: "Play/pause" in window.last_actions.text())
    assert window.practice.isChecked(), "without a runner, nothing real can happen"
    window.close()


def test_fist_shows_that_gestures_are_off(qtbot: QtBot) -> None:
    camera = FakeCamera(seconds_per_picture=0.02)
    window = open_window(qtbot, make_engine(camera, FakeTracker((make_hand("fist"),))))
    click(qtbot, window)
    qtbot.waitUntil(lambda: "Gestures are off" in window.gesture.text())
    assert window.camera_status.text() == "Camera on"
    window.close()


def test_laser_pointer_is_drawn(qtbot: QtBot) -> None:
    camera = FakeCamera(seconds_per_picture=0.02)
    window = open_window(qtbot, make_engine(camera, FakeTracker((make_hand("point"),))))
    click(qtbot, window)
    qtbot.waitUntil(
        lambda: (
            window.preview.result is not None and window.preview.result.status.pointer is not None
        )
    )
    window.grab()
    window.close()


def test_mode_off_releases_the_camera_and_keeps_it_off(qtbot: QtBot) -> None:
    camera = FakeCamera()
    window = open_window(qtbot, make_engine(camera))
    click(qtbot, window)
    qtbot.waitUntil(lambda: window.preview.result is not None)
    window.mode.setCurrentIndex(window.mode.findData(Mode.OFF))
    qtbot.waitUntil(lambda: window.camera_status.text() == "Camera off")
    assert camera.released == 1
    assert not window.button.isEnabled()
    window.mode.setCurrentIndex(window.mode.findData(Mode.MUSIC))
    assert window.button.isEnabled()
    assert camera.released == 1
