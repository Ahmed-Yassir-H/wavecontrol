"""Runs the real app parts with made-up pictures and reports files, network and disk use.

test_privacy.py starts this as a separate program, so it watches everything the app does,
including what its libraries do outside Python. With --leak it breaks the rules on purpose,
to prove that breaking them would be noticed.
"""

import json
import os
import socket
import sys
import time
from pathlib import Path
from typing import Any

import numpy as np
import psutil

written: list[str] = []
network: list[str] = []


def watch(event: str, details: tuple[Any, ...]) -> None:
    if event == "open":
        path, mode, flags = details
        writes = any(letter in (mode or "") for letter in "wax+") or (
            isinstance(flags, int) and flags & (os.O_WRONLY | os.O_RDWR | os.O_CREAT)
        )
        # "nul" is the nowhere file of Windows: nothing can be stored in it. Python opens it when
        # it asks a slow computer for the version of Windows. Real files are all still counted.
        if writes and str(path).lower() != os.devnull.lower():
            written.append(str(path))
    elif event in ("socket.connect", "socket.getaddrinfo", "socket.sendto", "socket.bind"):
        network.append(f"{event} {details[1:]}")


def main() -> None:
    import cv2
    from PySide6.QtWidgets import QApplication

    from wavecontrol.actions import ActionLog
    from wavecontrol.camera import Image
    from wavecontrol.control import Controller
    from wavecontrol.engine import Engine, State
    from wavecontrol.tracking import MediaPipeTracker
    from wavecontrol.ui.background import Background
    from wavecontrol.ui.main_window import MainWindow

    class NoiseCamera:
        """Random pictures, which cannot be squeezed small if something saves them."""

        def __init__(self) -> None:
            self.random = np.random.default_rng(1)
            self.pictures = 0

        def read(self) -> Image:
            time.sleep(0.03)
            self.pictures += 1
            return self.random.integers(0, 255, (480, 640, 3), dtype=np.uint8)

        def release(self) -> None:
            pass

    camera = NoiseCamera()
    practice = ActionLog()
    app = QApplication([])
    engine = Engine(lambda: camera, MediaPipeTracker, Controller(practice))
    window = MainWindow(engine, practice)
    window.show()
    background = Background(engine, practice)
    background.start()
    me = psutil.Process()
    connections: set[str] = set()
    # Loading is finished. From here on, only the running app is measured.
    sys.addaudithook(watch)
    window.button.click()
    while engine.latest is None:
        assert engine.error is None, engine.error
        app.processEvents()
        time.sleep(0.005)
    disk_before = me.io_counters().write_bytes
    processed = 0
    leak = "--leak" in sys.argv
    listener: socket.socket | None = None
    last = None
    end = time.monotonic() + 4
    while time.monotonic() < end:
        app.processEvents()
        if engine.latest is not last:
            last = engine.latest
            processed += 1
            if leak:
                leak = False
                cv2.imwrite("leak.png", camera.read())
                Path("leak.txt").write_text("leak")
                listener = socket.create_server(("127.0.0.1", 0))
        connections |= {str(c.raddr or c.laddr) for c in me.net_connections(kind="inet")}
        time.sleep(0.01)
    disk_bytes = me.io_counters().write_bytes - disk_before
    window.close()
    background.close()
    if listener:
        listener.close()
    assert engine.state is State.OFF
    report = {
        "processed": processed,
        "written": written,
        "network": network,
        "connections": sorted(connections),
        "disk_bytes": disk_bytes,
    }
    print("REPORT " + json.dumps(report))


if __name__ == "__main__":
    main()
