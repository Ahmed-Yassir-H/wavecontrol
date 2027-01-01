"""Reads the shape of one hand from its 21 points.

Everything is measured relative to the size of the palm, so it works near and far, and for
left and right hands. The limits come from one recording session with one person. They are
starting points, and will be checked with other people in milestone 6.
"""

from dataclasses import dataclass
from enum import StrEnum
from math import dist, hypot

from wavecontrol.tracking import Hand

WRIST, THUMB_TIP, INDEX_KNUCKLE, INDEX_TIP = 0, 4, 5, 8
MIDDLE_KNUCKLE, MIDDLE_TIP, LITTLE_KNUCKLE = 9, 12, 17
KNUCKLES = (5, 9, 13, 17)
PALM = (0, 5, 9, 13, 17)


class Gesture(StrEnum):
    SWIPE_RIGHT = "swipe_right"
    SWIPE_LEFT = "swipe_left"
    OPEN_PALM = "open_palm"
    PINCH = "pinch"
    POINT = "point"
    FIST = "fist"


# Gestures that are a still hand shape. A swipe is a movement: see swipes.py.
SHAPES = (Gesture.OPEN_PALM, Gesture.PINCH, Gesture.POINT, Gesture.FIST)


@dataclass(frozen=True)
class Reading:
    """What one picture says about one hand. Lengths are in picture heights."""

    scores: dict[Gesture, float]  # How well the hand fits each shape, from 0 to 1.
    x: float  # Middle of the palm.
    y: float
    size: float  # From the wrist to the middle knuckle.
    fingertip: tuple[float, float]  # Tip of the middle finger.
    still_pinched: bool  # A looser check, for a pinch that has already started.
    reach: tuple[float, ...]  # How straight each finger is, from index to little finger.
    gap: float  # Between thumb and index fingertip, in palm sizes.
    palm_width: float  # In palm sizes. Small when the hand is seen from its edge.
    pointing_at: tuple[float, float]  # Index fingertip, from 0 to 1 across the picture.
    hand: Hand


def rises(value: float, low: float, high: float) -> float:
    """0 below low, 1 above high, and in between it rises evenly."""
    return min(1.0, max(0.0, (value - low) / (high - low)))


def falls(value: float, low: float, high: float) -> float:
    return 1.0 - rises(value, low, high)


def read_hand(hand: Hand, aspect: float) -> Reading:
    """Aspect is the picture's width divided by its height."""
    p = [(point.x * aspect, point.y) for point in hand.points]
    size = max(dist(p[WRIST], p[MIDDLE_KNUCKLE]), 1e-6)

    # Compares the fingertip with the finger's middle joint, both measured from the wrist.
    # A straight finger gives about 1.3 and a curled one about 0.6.
    reach = [
        dist(p[knuckle + 3], p[WRIST]) / max(dist(p[knuckle + 1], p[WRIST]), 1e-6)
        for knuckle in KNUCKLES
    ]
    index, others = reach[0], reach[1:]
    gap = dist(p[THUMB_TIP], p[INDEX_TIP]) / size
    palm_width = dist(p[INDEX_KNUCKLE], p[LITTLE_KNUCKLE]) / size
    # How far the fingers point up in the picture. Low when they point at the camera.
    index_up = (p[INDEX_KNUCKLE][1] - p[INDEX_TIP][1]) / size
    middle_up = (p[MIDDLE_KNUCKLE][1] - p[MIDDLE_TIP][1]) / size

    # The other fingers are curled, or point up. Around a cup they do neither.
    pinch_others = max(falls(max(others), 0.8, 1.0), rises(middle_up, 0.2, 0.5))

    scores = {
        Gesture.OPEN_PALM: min(
            rises(min(reach), 1.0, 1.2),
            rises(palm_width, 0.3, 0.55),  # The palm faces the camera, not its edge.
            falls(palm_width, 1.0, 1.2),  # And it is not tipped towards the camera.
            rises(gap, 0.5, 0.8),  # A hand around a cup has the thumb near the fingers.
            rises(middle_up, 0.2, 0.5),
        ),
        # Strict: a relaxed hand is half closed, for example while typing.
        Gesture.FIST: falls(max(reach), 0.72, 0.82),
        Gesture.POINT: min(
            rises(index, 1.0, 1.2),
            # Strict, because a hand on the face is half curled. Many people cannot curl the
            # little finger as far as the others, so it gets more room.
            falls(max(others[0], others[1], others[2] - 0.15), 0.72, 0.88),
            # Many people point at the screen, so the finger looks short or goes sideways.
            rises(index_up, -0.5, -0.2),
            rises(gap, 0.5, 0.75),  # A half-open pinch is not pointing.
        ),
        Gesture.PINCH: min(
            falls(gap, 0.28, 0.4),
            rises(index, 0.8, 0.95),  # In a fist the index finger is curled too.
            pinch_others,
        ),
    }
    # Points outside the picture are guesses, so a hand that is cut off does not count.
    outside = sum(not (0 <= q.x <= 1 and 0 <= q.y <= 1) for q in hand.points)
    if outside > 2:
        scores = dict.fromkeys(scores, 0.0)

    tip = hand.points[INDEX_TIP]
    return Reading(
        scores=scores,
        x=sum(p[i][0] for i in PALM) / len(PALM),
        y=sum(p[i][1] for i in PALM) / len(PALM),
        size=size,
        fingertip=p[MIDDLE_TIP],
        still_pinched=gap < 0.5 and index > 0.9 and pinch_others > 0.5,
        reach=tuple(reach),
        gap=gap,
        palm_width=palm_width,
        pointing_at=(tip.x, tip.y),
        hand=hand,
    )


def distance(a: Reading, b: Reading) -> float:
    return hypot(a.x - b.x, a.y - b.y)
