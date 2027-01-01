"""Draws the icon of the installed app. Usage: uv run --group build python scripts/make_icon.py"""

import io
import os
from pathlib import Path

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

from PIL import Image
from PySide6.QtCore import QBuffer
from PySide6.QtWidgets import QApplication

from wavecontrol.ui.background import make_icon
from wavecontrol.ui.theme import GREEN

TARGET = Path(__file__).resolve().parents[1] / "installer" / "icon.ico"


def main() -> None:
    app = QApplication([])
    buffer = QBuffer()
    make_icon(GREEN, 256).pixmap(256, 256).toImage().save(buffer, "PNG")  # type: ignore[call-overload]
    picture = Image.open(io.BytesIO(buffer.data().data()))
    picture.save(TARGET, sizes=[(size, size) for size in (16, 24, 32, 48, 64, 128, 256)])
    print(f"Saved {TARGET}")
    del app


if __name__ == "__main__":
    main()
