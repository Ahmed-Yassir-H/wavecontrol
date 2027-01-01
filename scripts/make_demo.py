"""Makes the demo and the pictures for the README, without showing a real person.

Usage: uv run --group build python scripts/make_demo.py

It records the real app with the real hand tracking. Only the hand in front of the camera is
painted, and the slides beside it are drawn here. They change only when the app says so.
"""

import io
import sys
import tempfile
import time
from collections.abc import Callable
from pathlib import Path

from PIL import Image as Picture
from PySide6.QtCore import QBuffer, QRectF, Qt
from PySide6.QtGui import QColor, QFont, QPainter, QPixmap
from PySide6.QtWidgets import QApplication

ROOT = Path(__file__).resolve().parents[1]
sys.path.append(str(ROOT / "tests"))

from drawn_hands import paint
from made_up_hands import make_hand
from wavecontrol.camera import Image
from wavecontrol.desktop import DesktopActions, Key
from wavecontrol.settings import Settings, SettingsStore, Theme
from wavecontrol.tracking import Hand, MediaPipeTracker
from wavecontrol.ui.app import App, Outside

IMAGES = ROOT / "docs" / "images"
SIZE = (960, 500)
PICTURES_PER_SECOND = 10
SLIDES = (
    ("#1F6B3A", "Hello!", "Slides, music and volume with your hands"),
    ("#234E8C", "Swipe", "An open palm, or a closed hand thrown open"),
    ("#7A3B8F", "Point", "Your finger becomes a laser pointer"),
)
# What the painted hand does: when it begins, how long it takes, and what.
SCRIPT = (("swipe", 1.0, 2.4), ("swipe", 4.4, 2.4), ("point", 7.8, 3.2), ("palm", 12.0, 2.6))
SECONDS = 15.5


def hands_at(t: float) -> tuple[Hand, ...]:
    for what, start, length in SCRIPT:
        now = t - start
        if 0 <= now < length:
            if what == "swipe":
                share = min(1.0, max(0.0, (now - 1.3) / 0.35))
                return (make_hand("palm", 0.34 + 0.36 * share, 0.45, 0.24),)
            if what == "point":
                return (make_hand("point", 0.4 + 0.08 * now, 0.45, 0.24),)
            return (make_hand("palm", 0.5, 0.45, 0.24),)
    return ()


class PaintedCamera:
    def __init__(self, scene: Callable[[float], tuple[Hand, ...]]) -> None:
        self._scene = scene
        self._start = time.perf_counter()
        self._next = self._start

    def read(self) -> Image:
        self._next = max(self._next + 1 / 30, time.perf_counter() - 1 / 30)
        time.sleep(max(0.0, self._next - time.perf_counter()))
        return paint(self._scene(time.perf_counter() - self._start))

    def release(self) -> None: ...


class DrawnSlides:
    """Stands in for the computer. It gets exactly the keys that a real one would get."""

    def __init__(self) -> None:
        self.slide, self.playing = 0, True

    def app_in_front(self) -> str:
        return "powerpnt.exe"

    def is_modifier_held(self) -> bool:
        return False

    def press(self, key: Key) -> bool:
        if key is Key.PAGE_DOWN:
            self.slide = min(len(SLIDES) - 1, self.slide + 1)
        elif key is Key.PAGE_UP:
            self.slide = max(0, self.slide - 1)
        elif key is Key.PLAY_PAUSE:
            self.playing = not self.playing
        return True

    def get_volume(self) -> float:
        return 0.5

    def set_volume(self, volume: float) -> None: ...


class NoShortcut:
    works = True

    def __init__(self, name: str, _: Callable[[], None]) -> None:
        self.name = name

    def close(self) -> None: ...


def draw(app: App, computer: DrawnSlides) -> QPixmap:
    """The app on the left, and the slides that it controls on the right."""
    whole = QPixmap(*SIZE)
    whole.fill(QColor("#101214"))
    painter = QPainter(whole)
    painter.setRenderHint(QPainter.RenderHint.SmoothPixmapTransform)
    painter.setRenderHint(QPainter.RenderHint.Antialiasing)
    window = app.window.grab()
    window.setDevicePixelRatio(1)  # Otherwise large text on this computer makes it smaller.
    window = window.scaledToHeight(SIZE[1] - 20, Qt.TransformationMode.SmoothTransformation)
    painter.drawPixmap(10, 10, window)
    left = window.width() + 24
    area = QRectF(left, 90, SIZE[0] - left - 12, 0.5625 * (SIZE[0] - left - 12))
    colour, title, text = SLIDES[computer.slide]
    painter.fillRect(area, QColor(colour))
    painter.setPen(QColor("white"))
    font = QFont(painter.font())
    for words, size, place in (
        (title, 34, area.adjusted(10, 20, -10, -80)),
        (text, 14, area.adjusted(20, 120, -20, -30)),
    ):
        font.setPixelSize(size)
        painter.setFont(font)
        painter.drawText(place, int(Qt.AlignmentFlag.AlignCenter | Qt.TextFlag.TextWordWrap), words)
    result = app.engine.latest
    if result and result.status.pointer:
        x, y = result.status.pointer
        painter.setBrush(QColor("#FF1F3D"))
        painter.drawEllipse(
            QRectF(area.x() + x * area.width() - 7, area.y() + y * area.height() - 7, 14, 14)
        )
    font.setPixelSize(15)
    painter.setFont(font)
    music = "Music: playing" if computer.playing else "Music: paused"
    painter.drawText(
        QRectF(left, 30, area.width(), 40),
        int(Qt.AlignmentFlag.AlignCenter),
        f"Slide {computer.slide + 1} of {len(SLIDES)}     {music}",
    )
    painter.setPen(QColor("#9AA4B2"))
    font.setPixelSize(12)
    painter.setFont(font)
    painter.drawText(
        QRectF(left, SIZE[1] - 50, area.width(), 40),
        int(Qt.AlignmentFlag.AlignCenter | Qt.TextFlag.TextWordWrap),
        "The hand is painted. The app and the hand tracking are real.",
    )
    painter.end()
    return whole


def as_picture(pixmap: QPixmap) -> Picture.Image:
    buffer = QBuffer()
    pixmap.toImage().save(buffer, "PNG")  # type: ignore[call-overload]
    return Picture.open(io.BytesIO(buffer.data().data())).convert("RGB")


def main() -> None:
    qt = QApplication([])
    computer = DrawnSlides()
    with tempfile.TemporaryDirectory() as name:
        folder = Path(name)
        SettingsStore(folder / "settings.json").change(Settings(setup_done=True, theme=Theme.DARK))
        app = App(
            Outside(
                open_camera=lambda _: PaintedCamera(hands_at),
                list_cameras=lambda: ["Painted camera"],
                make_tracker=MediaPipeTracker,
                make_actions=lambda: DesktopActions(computer),
                make_shortcut=NoShortcut,
                folder=folder,
            )
        )
        app.window.setAttribute(Qt.WidgetAttribute.WA_DontShowOnScreen)
        app.window.show()
        app.window.button.click()
        while app.engine.latest is None:
            qt.processEvents()
            time.sleep(0.01)
        pictures: list[Picture.Image] = []
        start = time.perf_counter()
        while (now := time.perf_counter() - start) < SECONDS:
            qt.processEvents()
            if now >= len(pictures) / PICTURES_PER_SECOND:
                pictures.append(as_picture(draw(app, computer)))
            time.sleep(0.003)
        print(f"{len(pictures)} pictures, ended on slide {computer.slide + 1}, {app.log.lines}")
        if computer.slide != 2 or computer.playing:
            raise SystemExit("The app did not do everything in the demo. Nothing was saved.")
        IMAGES.mkdir(parents=True, exist_ok=True)
        few_colours = [p.quantize(64, method=Picture.Quantize.MEDIANCUT) for p in pictures]
        few_colours[0].save(
            IMAGES / "demo.gif",
            save_all=True,
            append_images=few_colours[1:],
            duration=1000 // PICTURES_PER_SECOND,
            loop=0,
            optimize=True,
        )
        app.engine.stop()
        app.open_settings()
        if app.settings_dialog:
            app.settings_dialog.pages.setCurrentIndex(1)
            qt.processEvents()
            as_picture(app.settings_dialog.grab()).save(IMAGES / "settings.png", optimize=True)
            app.settings_dialog.reject()
        app.window.close()
        app.close()
    for path in sorted(IMAGES.iterdir()):
        print(f"{path.name}: {path.stat().st_size / 1e6:.2f} MB")


if __name__ == "__main__":
    main()
