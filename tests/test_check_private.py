import subprocess
from pathlib import Path

import pytest

from check_private import find_problems, problem_with_file, problems_in_text

# Built from pieces, so this file does not set off the check itself.
PRIVATE_EMAIL = "someone" + "@" + "mail.test"
HOME_FOLDER = "C:" + r"\Users" + r"\someone\notes.txt"
SAFE_EMAIL = "1+user@users.noreply.github.com"


@pytest.mark.parametrize(
    "text", [PRIVATE_EMAIL, "+" + PRIVATE_EMAIL, HOME_FOLDER, "/home" + "/someone/x"]
)
def test_personal_data_is_found_but_not_repeated(text: str) -> None:
    problems = problems_in_text(f"before {text} after")
    assert problems
    assert "someone" not in " ".join(problems)


@pytest.mark.parametrize(
    "text", [SAFE_EMAIL, "noreply@github.com", "me@example.com", "a @ b", "+@pytest.mark.skipif"]
)
def test_safe_text_passes(text: str) -> None:
    assert problems_in_text(text) == set()


@pytest.mark.parametrize(
    "name",
    [
        ".env",
        ".env.local",
        "face.jpg",
        "src/hand.PNG",
        "x.mp4",
        "volunteers/1.csv",
        "run.log",
        "models/hand_landmarker.task",
        "me.landmarks.json",
    ],
)
def test_forbidden_files_are_found(name: str) -> None:
    assert problem_with_file(name, 10)


@pytest.mark.parametrize("name", ["README.md", ".env.example", "docs/images/demo.gif", "src/a.py"])
def test_normal_files_pass(name: str) -> None:
    assert problem_with_file(name, 10) is None


def test_very_large_files_are_found() -> None:
    assert problem_with_file("big.bin", 3_000_000)


def test_deleted_files_and_author_emails_are_still_found(tmp_path: Path) -> None:
    def git(*args: str, email: str = SAFE_EMAIL) -> None:
        who = ["-c", "user.name=Test", "-c", f"user.email={email}", "-c", "commit.gpgsign=false"]
        subprocess.run(["git", *who, *args], cwd=tmp_path, check=True, capture_output=True)

    git("init", "-b", "main")
    (tmp_path / "a.txt").write_text("fine")
    git("add", ".")
    git("commit", "-m", "clean")
    assert find_problems(tmp_path) == []

    (tmp_path / "face.jpg").write_bytes(b"picture")
    git("add", ".")
    git("commit", "-m", "picture")
    git("rm", "face.jpg")
    git("commit", "-m", "remove it", email=PRIVATE_EMAIL)
    problems = " ".join(find_problems(tmp_path))
    assert "face.jpg" in problems
    assert "email address" in problems
