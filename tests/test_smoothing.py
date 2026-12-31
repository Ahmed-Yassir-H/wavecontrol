import random
from statistics import pstdev

import pytest

from wavecontrol.smoothing import Smooth, SteadyPointer


def test_smooth_behaves_the_same_at_any_frame_rate() -> None:
    ends = []
    for fps in (15, 60):
        smooth = Smooth(0.1)
        smooth.update(0, 0)
        for number in range(1, round(0.2 * fps) + 1):
            value = smooth.update(number / fps, 1)
        ends.append(value)
    assert ends[0] == pytest.approx(ends[1], abs=0.01)


def test_pointer_is_steady_when_still_and_quick_when_moving() -> None:
    shake = random.Random(3)
    pointer = SteadyPointer()
    raw = [0.5 + shake.gauss(0, 0.01) for _ in range(300)]
    steady = [pointer.update(number / 30, value) for number, value in enumerate(raw)]
    assert pstdev(steady[30:]) < 0.6 * pstdev(raw[30:])

    for number in range(300, 315):
        value = pointer.update(number / 30, 0.9)
    assert value == pytest.approx(0.9, abs=0.05)


def test_pointer_accepts_a_repeated_time() -> None:
    pointer = SteadyPointer()
    pointer.update(1, 0.5)
    assert pointer.update(1, 0.9) == 0.5
