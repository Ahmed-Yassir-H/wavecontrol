"""Paints a made-up hand, so that the real hand tracking can be tested without a camera."""

import cv2
import numpy as np

from wavecontrol.camera import Image
from wavecontrol.tracking import Hand

SKIN, SHADE, WALL = (150, 180, 225), (105, 135, 185), (120, 110, 95)  # Blue, green, red.
LONGER = 1.3  # The painted palm and pointing work well. Fists and pinches do not.
FINGERS = ((1, 2, 3, 4), (5, 6, 7, 8), (9, 10, 11, 12), (13, 14, 15, 16), (17, 18, 19, 20))


def paint(hands: tuple[Hand, ...], width: int = 640, height: int = 480) -> Image:
    """A picture as a camera would give it, so it is not mirrored yet."""
    picture = np.full((height, width, 3), WALL, np.uint8)
    for hand in hands:
        knuckles = hand.points[9].y
        # The tracking puts the wrist higher than it is drawn, so the palm is drawn longer.
        dots = [
            (
                round((1 - p.x) * width),
                round((knuckles + (p.y - knuckles) * (LONGER if p.y > knuckles else 1)) * height),
            )
            for p in hand.points
        ]
        size = float(np.hypot(dots[9][0] - dots[0][0], dots[9][1] - dots[0][1]))
        thick = max(4, round(0.26 * size))
        arm = (2 * dots[0][0] - dots[9][0], 2 * dots[0][1] - dots[9][1])
        cv2.line(picture, dots[0], arm, SKIN, round(2.0 * thick), cv2.LINE_AA)
        palm = np.array([dots[i] for i in (0, 1, 2, 5, 9, 13, 17)], np.int32)
        cv2.fillConvexPoly(picture, cv2.convexHull(palm), SKIN, cv2.LINE_AA)
        cv2.polylines(picture, [cv2.convexHull(palm)], True, SKIN, thick, cv2.LINE_AA)
        for finger in FINGERS:
            line = [np.array([dots[i] for i in finger], np.int32)]
            cv2.polylines(picture, line, False, SHADE, thick + 4, cv2.LINE_AA)
            cv2.polylines(picture, line, False, SKIN, thick, cv2.LINE_AA)
    return shade(picture)


def shade(picture: Image) -> Image:
    """Makes the drawing look round. The hand tracking does not see a flat hand as a hand."""
    is_hand = np.abs(picture.astype(int) - np.array(WALL)).sum(axis=2) > 40
    inside = cv2.distanceTransform(is_hand.astype(np.uint8), cv2.DIST_L2, 5)
    light = np.where(is_hand, 0.62 + 0.38 * np.sqrt(np.clip(inside / 18, 0, 1)), 1.0)
    shaded = picture.astype(np.float32) * light[..., None].astype(np.float32)
    return np.asarray(cv2.GaussianBlur(shaded, (3, 3), 0), np.uint8)
