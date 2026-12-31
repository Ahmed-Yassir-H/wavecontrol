"""A guided check with REAL actions, on a practice page in the browser.

Usage: uv run python scripts/real_check.py

It changes slides, music and volume for real, and puts the volume back at the end.
Saves only hand-point numbers, in the recordings folder, which Git ignores.
"""

import json
import time
import webbrowser
from collections import Counter
from collections.abc import Callable
from pathlib import Path
from typing import Any

from PySide6.QtCore import Qt
from PySide6.QtGui import QGuiApplication
from PySide6.QtWidgets import QApplication, QLabel, QMessageBox

from record_points import FOLDER, as_numbers
from wavecontrol.actions import Action, ActionLog, Command
from wavecontrol.camera import Webcam
from wavecontrol.control import Controller, Mode
from wavecontrol.desktop import ActionRunner, DesktopActions
from wavecontrol.engine import Engine, State
from wavecontrol.tracking import MediaPipeTracker
from wavecontrol.ui.background import FLOATING, Background
from wavecontrol.windows import EmergencyShortcut, WindowsSystem

HOTKEY_NAME = "Ctrl+Alt+X"
PAGE = Path(__file__).with_name("try_it.html")
INTRO = (
    "This check uses REAL actions on a practice page. Your volume is put back at the end.\n\n"
    "1. Click OK. A page opens in your browser and the camera turns on.\n"
    "2. On the page, click 'Start the quiet music', and leave the page in front.\n"
    "3. Follow the text at the bottom of the screen for about 2 minutes.\n\n"
    f"To stop at any time, press {HOTKEY_NAME}."
)
S, M = Mode.SLIDES, Mode.MUSIC
STEPS: tuple[tuple[str, Mode, str, float], ...] = (
    ("music", S, "Click 'Start the quiet music' on the page. Keep the page in front", 12),
    ("swipe_right", S, "SWIPE RIGHT 5 times, open hand (next slide)", 18),
    ("swipe_left", S, "SWIPE LEFT 5 times, open hand (previous slide)", 18),
    ("point", S, "POINT and move the red dot around the screen", 8),
    ("pinch_up", S, "PINCH, keep it closed, and move UP (louder)", 7),
    ("pinch_down", S, "PINCH, keep it closed, and move DOWN (quieter)", 7),
    ("track_right", M, "SWIPE RIGHT 3 times (next track)", 13),
    ("palm_pause", M, "Hold an OPEN PALM still (music stops)", 5),
    ("palm_play", M, "Lower your hand, then hold an OPEN PALM again (music plays)", 7),
    ("fist_off", M, "Hold a FIST until the red label says 'gestures off'", 6),
    ("while_off", M, "SWIPE a few times. Nothing should happen", 7),
    ("fist_on", M, "Hold a FIST again until the gestures are back on", 7),
)


def main() -> int:
    app = QApplication([])
    app.setQuitOnLastWindowClosed(False)
    ask = QMessageBox()
    ask.setWindowTitle("WaveControl")
    ask.setText(INTRO)
    ask.setStandardButtons(QMessageBox.StandardButton.Ok | QMessageBox.StandardButton.Cancel)
    ask.setWindowFlag(Qt.WindowType.WindowStaysOnTopHint)
    if ask.exec() != QMessageBox.StandardButton.Ok:
        print("Cancelled. The camera stayed off.")
        return 1

    log = ActionLog()
    happened: list[tuple[Command, str | None]] = []

    def report(command: Command, problem: str | None) -> None:
        happened.append((command, problem))
        log.report(command, problem)

    system = WindowsSystem()
    volume = system.get_volume()
    runner = ActionRunner(lambda: DesktopActions(WindowsSystem()), report)
    engine = Engine(Webcam, MediaPipeTracker, Controller(runner, Mode.SLIDES))
    stopped_at: list[float] = []

    def stop_everything() -> None:
        stopped_at.append(time.perf_counter())
        engine.request_stop()
        runner.forget()

    shortcut = EmergencyShortcut(HOTKEY_NAME, stop_everything)
    background = Background(engine, log)
    text = QLabel(None, FLOATING)
    text.setAttribute(Qt.WidgetAttribute.WA_ShowWithoutActivating)
    text.setAlignment(Qt.AlignmentFlag.AlignCenter)
    text.setStyleSheet(
        "background: #10201f; color: white; font-size: 26px; font-weight: 600; padding: 14px;"
    )
    screen = QGuiApplication.primaryScreen().availableGeometry()
    text.setGeometry(screen.left(), screen.bottom() - 90, screen.width(), 90)

    def wait(seconds: float, each: Callable[[float], None], done: Callable[[], bool]) -> None:
        end = time.monotonic() + seconds
        while (left := end - time.monotonic()) > 0 and not done():
            app.processEvents()
            each(left)
            time.sleep(0.003)

    webbrowser.open(PAGE.as_uri())
    engine.start()
    background.start()
    text.show()
    print(f"shortcut works: {shortcut.works}")
    steps: dict[str, list[dict[str, Any]]] = {}
    seen = [0.0]

    for name, mode, words, seconds in STEPS:
        engine.set_mode(mode)
        for phase, length, prefix in (("ready", 4.0, "Get ready"), ("now", seconds, "NOW")):
            frames = steps.setdefault(name if phase == "now" else f"{name} (before)", [])
            before = len(happened)
            switches: list[bool] = []

            def each(
                left: float,
                prefix: str = prefix,
                words: str = words,
                frames: list[dict[str, Any]] = frames,
                switches: list[bool] = switches,
            ) -> None:
                text.setText(f"{prefix} ({left:.0f}): {words}")
                result = engine.latest
                if result is None or result.captured_at == seen[0]:
                    return
                seen[0] = result.captured_at
                if result.status.switched:
                    switches.append(result.status.enabled)
                frames.append(
                    {
                        "time": round(result.captured_at, 4),
                        "hands": as_numbers(result.hands),
                        "brightness": round(result.brightness),
                        "delay": round(result.delay, 4),
                    }
                )

            wait(length, each, lambda: bool(stopped_at) or engine.error is not None)
            done = happened[before:]
            counts = Counter(
                f"{c.action}{f' ({problem})' if problem else ''}"
                for c, problem in done
                if c.action is not Action.VOLUME
            )
            change = sum(c.change for c, problem in done if not problem)
            parts = [f"{what} x{count}" for what, count in counts.items()]
            parts += [f"volume {change:+.0%}, now {system.get_volume():.0%}"] if change else []
            parts += [f"gestures {'on' if on else 'off'}" for on in switches]
            rate = len(frames) / length
            found = sum(bool(f["hands"]) for f in frames) / max(1, len(frames))
            label = f"{name} {phase}"
            print(f"{label:18} {rate:3.0f} fps, hand {found:4.0%}: {', '.join(parts) or 'nothing'}")
        if stopped_at or engine.error:
            break

    text.show()
    if not stopped_at and not engine.error:
        wait(
            20,
            lambda left: text.setText(f"Last step ({left:.0f}): press {HOTKEY_NAME}"),
            lambda: bool(stopped_at),
        )
    if stopped_at:
        while engine.state is not State.OFF:
            time.sleep(0.001)
        print(f"emergency stop: camera released in {time.perf_counter() - stopped_at[0]:.2f} s")
    print(f"camera problem: {engine.error}, stopped: {engine.stop()}")
    system.set_volume(volume)
    print(f"volume put back to {system.get_volume():.0%}")
    end = time.monotonic() + 3
    text.setText("Finished. Thank you! The camera is off and your volume is back.")
    wait(3, lambda _: None, lambda: time.monotonic() > end)
    background.close()
    text.close()
    shortcut.close()
    runner.close()

    FOLDER.mkdir(exist_ok=True)
    path = FOLDER / time.strftime("%Y%m%d-%H%M%S-real.landmarks.json")
    path.write_text(json.dumps({"width": 640, "height": 480, "steps": steps}))
    print(f"Saved numbers only: {path.name}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
