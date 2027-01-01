"""Looks for memory leaks and slowdowns. Usage: uv run python scripts/long_test.py [--minutes 30]

Runs the complete app with the real hand tracking on painted hands. It needs no camera, shows no
window and changes nothing on the computer. With --webcam it uses the real camera instead.
"""

import argparse
import os
import sys
import tempfile
import time
from collections import Counter
from collections.abc import Callable, Sequence
from dataclasses import dataclass
from pathlib import Path
from statistics import mean, median

import numpy as np
import psutil

ROOT = Path(__file__).resolve().parents[1]
sys.path.append(str(ROOT / "tests"))
WARM_UP = 3  # Minutes. Libraries still load things at the beginning.
# More than this is a leak or a slowdown.
MOST_MEMORY_MB, MOST_DELAY, MOST_THREADS = 30.0, 1.25, 1
SCENES = ("palm", "point", "swipe", "away")
SCENE_SECONDS = 3.0


@dataclass(frozen=True)
class Minute:
    memory_mb: float  # Reserved by the app. What Windows shows first can shrink by itself.
    threads: int
    handles: int
    processor: float  # Share of the whole computer.
    pictures: int
    found: float  # Share of pictures with a hand.
    delay_ms: float
    laptop_ms: float  # A fixed calculation. Slower means that the computer itself is slower.


def judge(minutes: Sequence[Minute]) -> list[str]:
    """Compares the last third with the first minutes after the warm-up. Returns problems."""
    steady = list(minutes)[WARM_UP:]
    if len(steady) < 4:
        return ["The test was too short to say anything."]
    size = max(2, len(steady) // 3)
    first, last = steady[:size], steady[-size:]

    def change(read: Callable[[Minute], float]) -> tuple[float, float]:
        return mean(map(read, first)), mean(map(read, last))

    problems = []
    before, after = change(lambda m: m.memory_mb)
    if after - before > MOST_MEMORY_MB:
        problems.append(f"Memory grew from {before:.0f} to {after:.0f} MB.")
    before, after = change(lambda m: m.delay_ms)
    laptop_before, laptop_after = change(lambda m: m.laptop_ms)
    # A warm or busy computer makes everything slower. Only what is left is the app's fault.
    if after * laptop_before / laptop_after > before * MOST_DELAY:
        problems.append(f"The delay grew from {before:.1f} to {after:.1f} ms.")
    before, after = change(lambda m: m.threads)
    if after - before > MOST_THREADS:
        problems.append(f"Threads grew from {before:.0f} to {after:.0f}.")
    before, after = change(lambda m: m.pictures)
    if after < 0.8 * before:
        problems.append(f"Pictures per minute fell from {before:.0f} to {after:.0f}.")
    return problems


def own_memory(process: psutil.Process) -> float:
    memory = process.memory_info()
    return float(getattr(memory, "private", memory.rss)) / 1e6


def fixed_calculation() -> float:
    """Milliseconds for always the same work. The best of several tries."""
    numbers = np.random.default_rng(0).random((300, 300))
    times = []
    for _ in range(15):
        begin = time.perf_counter()
        for _ in range(4):
            numbers @ numbers
        times.append((time.perf_counter() - begin) * 1000)
    return median(times)


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--minutes", type=int, default=30)
    parser.add_argument("--webcam", action="store_true", help="use the real camera")
    parser.add_argument("--minute", type=float, default=60, help="seconds per minute, for a try")
    options = parser.parse_args()
    os.environ["QT_QPA_PLATFORM"] = "offscreen"

    from PySide6.QtWidgets import QApplication

    from drawn_hands import paint
    from made_up_hands import make_hand
    from wavecontrol.camera import Camera, Image, Webcam
    from wavecontrol.control import Mode
    from wavecontrol.desktop import DesktopActions, Key
    from wavecontrol.engine import State
    from wavecontrol.settings import Settings, SettingsStore
    from wavecontrol.tracking import MediaPipeTracker
    from wavecontrol.ui.app import App, Outside

    class PaintedCamera:
        """Shows one scene after the other, 30 pictures per second."""

        def __init__(self, _: int) -> None:
            self._start = self._next = time.perf_counter()

        def read(self) -> Image:
            self._next += 1 / 30
            time.sleep(max(0.0, self._next - time.perf_counter()))
            t = time.perf_counter() - self._start
            scene, now = SCENES[int(t / SCENE_SECONDS) % len(SCENES)], t % SCENE_SECONDS
            if scene == "away" or now < 0.4:
                return paint(())
            if scene == "swipe":
                x = 0.35 + 0.35 * min(1.0, max(0.0, (now - 1.2) / 0.35))
                return paint((make_hand("palm", x, 0.45, 0.24),))
            return paint((make_hand(scene, 0.5, 0.45, 0.24),))  # type: ignore[arg-type]

        def release(self) -> None: ...

    class CountingSystem:
        """Counts actions instead of doing them."""

        def __init__(self) -> None:
            self.done: Counter[str] = Counter()
            self._volume = 0.5

        def app_in_front(self) -> str:
            return "powerpnt.exe"

        def is_modifier_held(self) -> bool:
            return False

        def press(self, key: Key) -> bool:
            self.done[key.name] += 1
            return True

        def get_volume(self) -> float:
            return self._volume

        def set_volume(self, volume: float) -> None:
            self.done["VOLUME"] += 1
            self._volume = 0.5

    class NoShortcut:
        name, works = "Ctrl+Alt+X", True

        def __init__(self, name: str, _: Callable[[], None]) -> None: ...

        def close(self) -> None: ...

    qt = QApplication([])
    system = CountingSystem()
    with tempfile.TemporaryDirectory() as name:
        folder = Path(name)
        SettingsStore(folder / "settings.json").change(Settings(setup_done=True))
        open_camera: Callable[[int], Camera] = Webcam if options.webcam else PaintedCamera
        app = App(
            Outside(
                open_camera=open_camera,
                list_cameras=lambda: ["Painted camera"],
                make_tracker=MediaPipeTracker,
                make_actions=lambda: DesktopActions(system),
                make_shortcut=NoShortcut,
                folder=folder,
            )
        )
        app.start()
        app.window.button.click()
        me = psutil.Process()
        # The calculation itself reserves about 270 MB once. That must not look like a leak.
        without = own_memory(me)
        fixed_calculation()
        extra = own_memory(me) - without
        me.cpu_percent()
        minutes: list[Minute] = []
        print(
            "minute  memory  threads  handles  processor  pictures  hand   delay  laptop",
            flush=True,
        )
        for number in range(1, options.minutes + 1):
            last, delays, found = None, [], 0
            end = time.monotonic() + options.minute
            while time.monotonic() < end:
                qt.processEvents()
                result = app.engine.latest
                if result is not None and result is not last:
                    last = result
                    delays.append(result.delay * 1000)
                    found += bool(result.hands)
                time.sleep(0.004)
            if app.engine.error:
                print(f"Stopped: {app.engine.error}")
                app.close()
                return 1
            minute = Minute(
                memory_mb=own_memory(me) - extra,
                threads=me.num_threads(),
                handles=me.num_handles() if sys.platform == "win32" else 0,
                processor=me.cpu_percent() / 100 / (psutil.cpu_count() or 1),
                pictures=len(delays),
                found=found / max(1, len(delays)),
                delay_ms=median(delays) if delays else 0.0,
                laptop_ms=fixed_calculation(),
            )
            minutes.append(minute)
            print(
                f"{number:6}{minute.memory_mb:7.0f}M{minute.threads:9}{minute.handles:9}"
                f"{minute.processor:11.0%}{minute.pictures:10}{minute.found:6.0%}{minute.delay_ms:6.1f}ms"
                f"{minute.laptop_ms:6.2f}ms",
                flush=True,
            )
            # Like a real user: hide and show the window, change the mode, restart the camera.
            app.window.setVisible(number % 4 < 2)
            app.engine.set_mode(Mode.MUSIC if number % 3 == 0 else Mode.SLIDES)
            if number % 5 == 0:
                app.engine.stop()
                app.engine.start()
        released = app.engine.stop()
        app.window.close()
        app.close()
    print(f"actions that would have been done: {dict(system.done)}")
    print(f"camera released: {released and app.engine.state is State.OFF}")
    problems = judge(minutes)
    print("\n".join(problems) if problems else "No leak and no slowdown found.")
    return 1 if problems else 0


if __name__ == "__main__":
    raise SystemExit(main())
