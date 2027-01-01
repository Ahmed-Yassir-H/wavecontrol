"""Made-up thrown swipes: a closed hand opens while it moves fast sideways."""

from made_up_hands import Shape, make_hand
from wavecontrol.tracking import Hand, Point


def blend(first: Hand, second: Hand, share: float) -> Hand:
    """A hand between two shapes. 0 is the first one, and 1 is the second one."""
    points = tuple(
        Point(a.x + (b.x - a.x) * share, a.y + (b.y - a.y) * share, 0.0)
        for a, b in zip(first.points, second.points, strict=True)
    )
    return Hand(points, first.side, first.side_confidence)


def smooth(share: float) -> float:
    """Starts and ends slowly, like a real movement."""
    share = min(1.0, max(0.0, share))
    return share * share * (3 - 2 * share)


def thrown_hand(
    t: float,
    start: float,
    end: float,
    rest: float = 0.4,
    seconds: float = 0.4,
    closed: Shape = "fist",
    opens: bool = True,
    size: float = 0.17,
) -> Hand:
    x = start + (end - start) * smooth((t - rest) / seconds)
    opened = smooth((t - rest - 0.1 * seconds) / (0.6 * seconds)) if opens else 0.0
    return blend(make_hand(closed, x, 0.55, size), make_hand("palm", x, 0.55, size), opened)
