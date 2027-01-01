import subprocess
import sys
from pathlib import Path

import pytest

if sys.platform != "win32":
    pytest.skip("Windows only", allow_module_level=True)

from wavecontrol.__main__ import only_copy

HOLD = """
import sys
from pathlib import Path
from wavecontrol.__main__ import only_copy
lock = only_copy(Path(sys.argv[1]))
print("locked" if lock else "refused", flush=True)
sys.stdin.read()
"""


def test_only_one_copy_runs_and_a_crash_does_not_block_the_next_start(tmp_path: Path) -> None:
    with subprocess.Popen(
        [sys.executable, "-c", HOLD, str(tmp_path)],
        stdin=subprocess.PIPE,
        stdout=subprocess.PIPE,
        text=True,
    ) as other:
        assert other.stdout is not None
        try:
            assert other.stdout.readline().strip() == "locked"
            assert only_copy(tmp_path) is None
        finally:
            other.kill()
        other.wait(10)
        lock = only_copy(tmp_path)
        assert lock is not None
        lock.unlock()
