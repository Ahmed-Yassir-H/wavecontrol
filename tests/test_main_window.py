from pytestqt.qtbot import QtBot

from wavecontrol.ui.main_window import MainWindow


def test_window_says_the_camera_is_off(qtbot: QtBot) -> None:
    window = MainWindow()
    qtbot.addWidget(window)
    assert window.camera_status.text() == "Camera off"
