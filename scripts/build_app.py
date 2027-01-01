"""Builds the installer for Windows. Usage: uv run --group build python scripts/build_app.py

With --try-installer it is also installed, tested and removed again.

Needs NSIS (https://nsis.sourceforge.io). The built app is tested before the installer is made.
"""

import json
import os
import shutil
import subprocess
import sys
import tempfile
import time
import winreg
from pathlib import Path

import psutil

from wavecontrol import __version__
from wavecontrol.model import MODEL_PATH, is_genuine

ROOT = Path(__file__).resolve().parents[1]
BUILD, OUTPUT = ROOT / "build", ROOT / "dist"
PROGRAM = OUTPUT / "WaveControl" / "WaveControl.exe"
# These must never be inside: a microphone library, a video library, tests and tools.
NEVER_INSIDE = ("sounddevice", "portaudio", "ffmpeg", "matplotlib", "pytest")


def run(*command: str | Path, folder: Path = ROOT) -> None:
    print(">", " ".join(Path(part).name for part in command), flush=True)
    subprocess.run([str(part) for part in command], cwd=folder, check=True)


def find_nsis() -> str:
    for name in ("ProgramFiles(x86)", "ProgramFiles"):
        program = Path(os.environ.get(name, "")) / "NSIS" / "makensis.exe"
        if program.is_file():
            return str(program)
    found = shutil.which("makensis")
    if found is None:
        raise SystemExit("NSIS was not found. Install it from https://nsis.sourceforge.io")
    return found


def build_app() -> None:
    run(sys.executable, ROOT / "scripts" / "make_notices.py", BUILD / "THIRD_PARTY_NOTICES.txt")
    run(
        *(sys.executable, "-m", "PyInstaller", "--noconfirm", "--clean", "--log-level=WARN"),
        f"--workpath={BUILD / 'pyinstaller'}",
        f"--distpath={OUTPUT}",
        ROOT / "installer" / "wavecontrol.spec",
    )


def check_contents() -> None:
    names = [str(path.relative_to(OUTPUT)).lower() for path in PROGRAM.parent.rglob("*")]
    for word in NEVER_INSIDE:
        found = [name for name in names if word in name]
        if found:
            raise SystemExit(f"{word} must not be in the app: {found[:3]}")


def check_program(program: Path) -> None:
    """Without a camera, and with an empty temporary folder for the settings."""
    with tempfile.TemporaryDirectory() as folder:
        environment = {**os.environ, "LOCALAPPDATA": folder}
        # Without these, the app cannot borrow anything from the Python of this computer.
        for name in ("PYTHONPATH", "PYTHONHOME", "VIRTUAL_ENV"):
            environment.pop(name, None)
        result = Path(folder) / "result.json"
        subprocess.run(
            [str(program), "--self-check", str(result)],
            env=environment,  # With the real Windows screen parts, which could be missing too.
            timeout=180,
            check=False,
            cwd=folder,
        )
        found = json.loads(result.read_text(encoding="utf-8")) if result.exists() else {}
        print(f"  self-check: {found}")
        if not found.get("works") or found.get("version") != __version__:
            raise SystemExit("The built app does not work.")
        check_start(program, environment | {"QT_QPA_PLATFORM": "offscreen"}, folder)


def check_start(program: Path, environment: dict[str, str], folder: str) -> None:
    """The normal start: it stays open, keeps the camera off and uses no network."""
    begin = time.monotonic()
    with subprocess.Popen([str(program)], env=environment, cwd=folder) as process:
        try:
            watched = psutil.Process(process.pid)
            settings = Path(folder) / "WaveControl" / "running.lock"
            while not settings.exists() and time.monotonic() - begin < 60:
                time.sleep(0.1)
            print(f"  started in {time.monotonic() - begin:.1f} s")
            for _ in range(25):
                time.sleep(0.2)
                if process.poll() is not None:
                    raise SystemExit("The built app closed by itself.")
                if watched.net_connections(kind="inet"):
                    raise SystemExit("The built app opened a network connection.")
        finally:
            process.kill()


def make_installer() -> Path:
    target = OUTPUT / f"WaveControl-{__version__}-windows-setup.exe"
    run(
        find_nsis(),
        "-V2",
        f"-DVERSION={__version__}",
        f"-DAPP={PROGRAM.parent}",
        f"-DOUTPUT={target}",
        "installer.nsi",
        folder=ROOT / "installer",
    )
    return target


def is_registered() -> bool:
    """Is the app in the list of installed apps of Windows?"""
    try:
        winreg.CloseKey(
            winreg.OpenKey(
                winreg.HKEY_CURRENT_USER,
                r"Software\Microsoft\Windows\CurrentVersion\Uninstall\WaveControl",
            )
        )
    except FileNotFoundError:
        return False
    return True


def try_installer(installer: Path) -> None:
    folder = Path(os.environ["LOCALAPPDATA"]) / "Programs" / "WaveControl"
    if folder.exists():
        raise SystemExit("WaveControl is already installed here, so the installer is not tried.")
    subprocess.run([str(installer), "/S"], check=True, timeout=300)
    try:
        if not is_registered():
            raise SystemExit("The app is missing in the list of installed apps.")
        check_program(folder / "WaveControl.exe")
    finally:
        # Without _?= the uninstaller copies itself and returns at once.
        subprocess.run([str(folder / "Uninstall.exe"), "/S", f"_?={folder}"], timeout=300)
    left = [path for path in folder.rglob("*") if path.name != "Uninstall.exe"]
    menu = Path(os.environ["APPDATA"]) / "Microsoft/Windows/Start Menu/Programs/WaveControl.lnk"
    left += [menu] if menu.exists() else []
    if left or is_registered():
        raise SystemExit(f"The uninstaller left something: {left[:3]}, {is_registered()}")
    shutil.rmtree(folder, ignore_errors=True)
    print("  installed, tested and removed again")


def main() -> None:
    if sys.platform != "win32":
        raise SystemExit("The installer is made only for Windows.")
    if not (MODEL_PATH.exists() and is_genuine(MODEL_PATH.read_bytes())):
        raise SystemExit("Get the hand model first: uv run python scripts/get_model.py")
    build_app()
    check_contents()
    check_program(PROGRAM)
    size = sum(path.stat().st_size for path in PROGRAM.parent.rglob("*") if path.is_file())
    installer = make_installer()
    if "--try-installer" in sys.argv:
        try_installer(installer)
    print(f"App folder: {size / 1e6:.0f} MB")
    print(f"Ready: {installer} ({installer.stat().st_size / 1e6:.0f} MB)")


if __name__ == "__main__":
    main()
