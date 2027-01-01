"""Collects the licences of everything inside the installed app.

Usage: uv run python scripts/make_notices.py <output file>
"""

import re
import sys
from importlib.metadata import Distribution, PackageNotFoundError, distribution
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
LICENCE_NAME = re.compile(r"(licen[cs]e|copying|notice|copyright)", re.IGNORECASE)
# MediaPipe asks for these, but they are left out of the installed app: see tracking.py.
LEFT_OUT = {"sounddevice", "cffi", "pycparser", "matplotlib", "pillow", "fonttools"}
LEFT_OUT |= {"contourpy", "cycler", "kiwisolver", "pyparsing", "python-dateutil"}

OTHER_PARTS = """\
Python (PSF-2.0), https://www.python.org
Microsoft Visual C++ runtime (part of Windows development tools, free to pass on)
Qt 6, inside PySide6 (LGPL-3.0). The Qt files are separate files in the program folder, so you can
replace them with your own version. Source code: https://code.qt.io
The full text of the LGPL-3.0 and the GPL-3.0 is further below.
Hand Landmarker model by Google (Apache-2.0),
  https://ai.google.dev/edge/mediapipe/solutions/vision/hand_landmarker
FlatBuffers by Google (Apache-2.0). The text of this licence is under mediapipe below.
throws.json was learned from IPN HandS by Gibran Benitez-Garcia, Jesus Olivares-Mercado,
  Gabriel Sanchez-Perez and Hiroki Takahashi (CC BY 4.0),
  https://github.com/GibranBenitez/IPN-hand, https://doi.org/10.3390/app15116321
"""


def runtime_packages() -> list[Distribution]:
    """WaveControl's own needs, and what those need in turn."""
    found: dict[str, Distribution] = {}
    waiting = ["wavecontrol"]
    while waiting:
        name = re.sub(r"[-_.]+", "-", waiting.pop()).lower()
        if name in found or name in LEFT_OUT:
            continue
        try:
            package = distribution(name)
        except PackageNotFoundError:
            continue  # Only needed on another system.
        found[name] = package
        for need in package.requires or []:
            match = re.match(r"[A-Za-z0-9_.-]+", need)
            if match and "extra ==" not in need:
                waiting.append(match[0])
    del found["wavecontrol"]
    return [found[name] for name in sorted(found)]


def heading(text: str) -> str:
    return f"\n{'=' * 78}\n{text}\n{'=' * 78}\n\n"


def main() -> None:
    target = Path(sys.argv[1])
    target.parent.mkdir(parents=True, exist_ok=True)
    sections = [
        "WaveControl contains software, a model and data made by others. Thank you!\n\n",
        OTHER_PARTS,
        heading("WaveControl (MIT)") + (ROOT / "LICENSE").read_text(encoding="utf-8"),
    ]
    missing = []
    for package in runtime_packages():
        info = package.metadata
        licence = info.get("License-Expression") or (info.get("License") or "").split("\n")[0]
        texts = [
            Path(str(package.locate_file(file))).read_text(encoding="utf-8", errors="replace")
            for file in package.files or []
            if LICENCE_NAME.search(file.name) and file.suffix not in (".py", ".pyc")
        ]
        if not texts:
            missing.append(f"{info['Name']} ({licence})")
        sections.append(heading(f"{info['Name']} {package.version} ({licence})") + "\n".join(texts))
    target.write_text("".join(sections), encoding="utf-8")
    print(f"Saved {target}. Packages without a licence text of their own: {missing or 'none'}")


if __name__ == "__main__":
    main()
