# Recipe for PyInstaller. Run it through scripts/build_app.py.

import sys
from pathlib import Path

from PyInstaller.utils.hooks import collect_dynamic_libs
from PyInstaller.utils.win32 import versioninfo as win

ROOT = Path(SPECPATH).parent
sys.path.insert(0, str(ROOT / "src"))

from wavecontrol import __version__

analysis = Analysis(
    [str(ROOT / "installer" / "start.py")],
    pathex=[str(ROOT / "src")],
    binaries=collect_dynamic_libs("mediapipe"),
    datas=[
        (str(ROOT / "models" / "hand_landmarker.task"), "models"),
        (str(ROOT / "src" / "wavecontrol" / "throws.json"), "wavecontrol"),
        (str(ROOT / "build" / "THIRD_PARTY_NOTICES.txt"), "."),
        (str(ROOT / "LICENSE"), "."),
    ],
    hiddenimports=["sklearn.neighbors", "comtypes.stream"],
    # Never used: see tracking.py. Without them there is no way to reach the microphone.
    excludes=["sounddevice", "_sounddevice_data", "matplotlib", "PIL", "fontTools", "tkinter"]
    + ["pytest", "PyInstaller", "mypy"],
)
# OpenCV's own video reader. The app reads the webcam through Windows and never opens videos.
analysis.binaries = [b for b in analysis.binaries if "opencv_videoio_ffmpeg" not in b[0]]

numbers = (*(int(part) for part in __version__.split(".")), 0)
details = {
    "ProductName": "WaveControl",
    "ProductVersion": __version__,
    "FileDescription": "WaveControl",
    "FileVersion": __version__,
    "InternalName": "WaveControl",
    "OriginalFilename": "WaveControl.exe",
    "LegalCopyright": "MIT License",
}
version = win.VSVersionInfo(
    ffi=win.FixedFileInfo(filevers=numbers, prodvers=numbers),
    kids=[
        win.StringFileInfo(
            [win.StringTable("040904B0", [win.StringStruct(*item) for item in details.items()])]
        ),
        win.VarFileInfo([win.VarStruct("Translation", [0x409, 1200])]),
    ],
)
program = EXE(
    PYZ(analysis.pure),
    analysis.scripts,
    exclude_binaries=True,
    name="WaveControl",
    icon=str(ROOT / "installer" / "icon.ico"),
    console=False,
    version=version,
    upx=False,
)
COLLECT(program, analysis.binaries, analysis.datas, name="WaveControl", upx=False)
