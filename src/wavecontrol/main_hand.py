"""Follows one hand and ignores all others."""

from wavecontrol.gestures import Reading, distance, read_hand
from wavecontrol.tracking import Hand

# A hand that is missing for longer than this has left.
LEFT_AFTER = 0.3
# Hands smaller than this, in picture heights, are too far away to read well.
SMALLEST = 0.07


class MainHand:
    def __init__(self) -> None:
        self._last: Reading | None = None
        self._seen_at = 0.0

    def choose(self, time: float, hands: tuple[Hand, ...], aspect: float) -> Reading | None:
        """The followed hand, or None if it is not in this picture."""
        readings = [read_hand(hand, aspect) for hand in hands]
        readings = [reading for reading in readings if reading.size >= SMALLEST]
        if self._last is not None and time - self._seen_at > LEFT_AFTER:
            self._last = None
        if not readings:
            return None
        if self._last is None:
            # Nobody is being followed yet: take the closest hand.
            chosen = max(readings, key=lambda reading: reading.size)
        else:
            last = self._last
            chosen = min(readings, key=lambda reading: distance(reading, last))
            # A hand cannot jump. If it seems to, this is another hand, so ignore it.
            reach = last.size * (1 + 8 * (time - self._seen_at))
            if distance(chosen, last) > reach:
                return None
        self._last = chosen
        self._seen_at = time
        return chosen

    def has_left(self, time: float) -> bool:
        return self._last is None or time - self._seen_at > LEFT_AFTER

    def reset(self) -> None:
        self._last = None
