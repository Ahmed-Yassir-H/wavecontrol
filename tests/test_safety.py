"""Reads the app's own code, to prove what it cannot do."""

import ast
from pathlib import Path

import pytest

import wavecontrol

FILES = sorted(Path(wavecontrol.__file__).parent.rglob("*.py"))
# Running programs, using the network, listening to the keyboard, deleting or running code.
FORBIDDEN_MODULES = {
    *("subprocess", "multiprocessing", "socket", "ssl", "urllib", "http", "requests", "httpx"),
    *("ftplib", "smtplib", "webbrowser", "shutil", "keyboard", "pynput", "pyautogui"),
    *("pickle", "marshal", "joblib", "runpy"),
}
FORBIDDEN_NAMES = {
    *("system", "popen", "startfile", "unlink", "remove", "rmdir", "removedirs", "rmtree"),
    *("imwrite", "imencode", "VideoWriter", "tofile", "save"),
    *("eval", "exec", "ShellExecuteW", "CreateProcessW"),
    *("SetWindowsHookExW", "SetWindowsHookExA", "keybd_event", "mouse_event", "SetCursorPos"),
}


@pytest.mark.parametrize("path", FILES, ids=lambda path: path.name)
def test_the_app_has_no_code_for_forbidden_things(path: Path) -> None:
    for node in ast.walk(ast.parse(path.read_text(encoding="utf-8"))):
        if isinstance(node, ast.Import):
            used = {name.name.split(".")[0] for name in node.names}
        elif isinstance(node, ast.ImportFrom):
            # Also finds: from os import system
            used = {(node.module or "").split(".")[0], *(name.name for name in node.names)}
        elif isinstance(node, ast.Attribute):
            used = {node.attr} if node.attr in FORBIDDEN_NAMES else set()
            if is_starting_the_interface(node):
                used = set()
        elif isinstance(node, ast.Name):
            # Without a module in front, only these are built into Python.
            used = {node.id} & {"eval", "exec", "compile", "__import__"}
        else:
            continue
        found = used & (FORBIDDEN_MODULES | FORBIDDEN_NAMES | {"compile", "__import__"})
        assert not found, f"{path.name}, line {node.lineno}: {found}"


def is_starting_the_interface(node: ast.Attribute) -> bool:
    """app.exec() only starts the window. It does not run any text as code."""
    return node.attr == "exec" and isinstance(node.value, ast.Name) and node.value.id == "app"
