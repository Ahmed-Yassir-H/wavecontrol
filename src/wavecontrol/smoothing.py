"""Removes shaking from numbers without making them feel slow."""

from math import exp, pi


class Smooth:
    """Follows a number with a short delay. The delay is in seconds, not in pictures,
    so it behaves the same with a fast and a slow camera."""

    def __init__(self, seconds: float) -> None:
        self._seconds = seconds
        self._value: float | None = None
        self._time = 0.0

    def update(self, time: float, value: float) -> float:
        if self._value is None:
            self._value = value
        else:
            share = 1 - exp(-max(0.0, time - self._time) / self._seconds)
            self._value += share * (value - self._value)
        self._time = time
        return self._value


class SteadyPointer:
    """The "1 euro" filter by Casiez, Roussel and Vogel (2012), written from their paper.

    Smooths a lot while the hand is nearly still, and very little while it moves fast.
    """

    def __init__(self, slowest: float = 1.0, eagerness: float = 4.0) -> None:
        self._slowest = slowest
        self._eagerness = eagerness
        self._value: float | None = None
        self._speed = 0.0
        self._time = 0.0

    def update(self, time: float, value: float) -> float:
        passed = time - self._time
        if self._value is None or passed <= 0:
            self._value = value if self._value is None else self._value
            self._time = time
            return self._value
        speed = (value - self._value) / passed
        self._speed += self._share(1.0, passed) * (speed - self._speed)
        cutoff = self._slowest + self._eagerness * abs(self._speed)
        self._value += self._share(cutoff, passed) * (value - self._value)
        self._time = time
        return self._value

    @staticmethod
    def _share(cutoff: float, passed: float) -> float:
        return 1 / (1 + 1 / (2 * pi * cutoff * passed))
