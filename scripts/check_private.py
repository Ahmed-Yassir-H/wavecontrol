"""Looks for personal data and camera files in the whole Git history.

Gitleaks looks for passwords and tokens. This looks for things it does not know about:
private email addresses, home folders, pictures, recordings and very large files.

Usage: python scripts/check_private.py [folder]
"""

import re
import subprocess
import sys
from pathlib import Path, PurePosixPath

# Starts with a letter or digit, so an added code line such as "+@pytest.mark" is not an address.
EMAIL = re.compile(r"\w[\w.+-]*@[\w-]+(?:\.[\w-]+)*\.[A-Za-z]{2,}")
HOME = re.compile(
    r"(?:[A-Za-z]:[\\/]+Users[\\/]+|/home/|/Users/|/c/Users/)([\w.-]+)", re.IGNORECASE
)
SAFE_EMAIL = re.compile(r"(?:@users\.noreply\.github\.com|^noreply@[\w.-]+|@example\.(?:com|org))$")
SAFE_HOMES = {"name", "you", "runner", "public"}

PICTURES = {".jpg", ".jpeg", ".png", ".bmp", ".webp", ".gif", ".tif", ".tiff", ".heic"}
NEVER = {".avi", ".mp4", ".mov", ".mkv", ".log", ".pem", ".key", ".pfx", ".task", ".tflite"}
NEVER |= {".pkl", ".joblib", ".npy", ".npz"}
NEVER_FOLDERS = {"recordings", "volunteers", "models", "data"}
PICTURE_FOLDER = "docs/images/"
LARGEST = 2_000_000


def git(folder: Path, *args: str) -> str:
    result = subprocess.run(["git", *args], cwd=folder, capture_output=True, check=True)
    return result.stdout.decode("utf-8", errors="replace")


def problems_in_text(text: str) -> set[str]:
    """Describe personal data without repeating it, so the report is safe to share."""
    found = set()
    for email in EMAIL.findall(text):
        if not SAFE_EMAIL.search(email):
            found.add(f"an email address at {email.split('@')[1]}")
    for name in HOME.findall(text):
        if name.lower() not in SAFE_HOMES:
            found.add("a home folder with a user name")
    return found


def problem_with_file(name: str, size: int) -> str | None:
    path = PurePosixPath(name.lower())
    if path.name == ".env" or (path.name.startswith(".env.") and path.name != ".env.example"):
        return f"{name}: settings file that may hold secrets"
    if path.suffix in NEVER or path.name.endswith(".landmarks.json"):
        return f"{name}: this kind of file must never be uploaded"
    if NEVER_FOLDERS & set(path.parts[:1]):
        return f"{name}: this folder must never be uploaded"
    if path.suffix in PICTURES and not name.startswith(PICTURE_FOLDER):
        return f"{name}: pictures are only allowed in {PICTURE_FOLDER}"
    if size > LARGEST:
        return f"{name}: larger than {LARGEST // 1_000_000} MB"
    return None


def files_in_history(folder: Path) -> dict[str, int]:
    """Every file name ever committed, including deleted ones, with its largest size."""
    names: dict[str, list[str]] = {}
    for line in git(folder, "rev-list", "--objects", "--all").splitlines():
        object_id, _, name = line.partition(" ")
        if name:
            names.setdefault(object_id, []).append(name)
    result = subprocess.run(
        ["git", "cat-file", "--batch-check=%(objectname) %(objecttype) %(objectsize)"],
        cwd=folder,
        input="\n".join(names),
        capture_output=True,
        text=True,
        check=True,
    )
    files: dict[str, int] = {}
    for line in result.stdout.splitlines():
        object_id, kind, size = line.split()
        if kind == "blob":
            for name in names[object_id]:
                files[name] = max(files.get(name, 0), int(size))
    return files


def find_problems(folder: Path) -> list[str]:
    problems = set()
    for name, size in files_in_history(folder).items():
        problem = problem_with_file(name, size)
        if problem:
            problems.add(problem)
    # Every commit: author, committer, message and changed lines.
    history = git(folder, "log", "--all", "-p", "-m", "--format=%x00%h%n%ae%n%ce%n%B")
    for commit in history.split("\0")[1:]:
        commit_id = commit.split("\n", 1)[0]
        problems |= {f"commit {commit_id}: {p}" for p in problems_in_text(commit)}
    return sorted(problems)


def main() -> int:
    folder = Path(sys.argv[1]) if len(sys.argv) > 1 else Path(__file__).resolve().parents[1]
    problems = find_problems(folder)
    for problem in problems:
        print(f"FOUND  {problem}")
    print("Stopped: remove these first." if problems else "No personal data found.")
    return 1 if problems else 0


if __name__ == "__main__":
    raise SystemExit(main())
