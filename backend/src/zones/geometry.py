"""
#############################################################################
### Zone geometry
###
### @file geometry.py
### @author Sebastian Russo
### @date 2026
#############################################################################

Pure polygon helpers: validation, anchor point of a box, and point-in-polygon.
Coordinates are normalized to the frame (0.0 to 1.0). The polygon boundary counts
as inside (OQ-2). No I/O and no OpenCV here.
"""

#Native imports
from typing import Sequence

#Third-party imports
from shapely.geometry import Point, Polygon
from shapely.validation import explain_validity

MIN_POINTS = 3
MAX_POINTS = 32
MIN_AREA = 0.0005  #Normalized area (fraction of the frame)


class ZoneInvalid(ValueError):
    """Raised when a polygon cannot be used as a zone. ``reason`` is a short machine code."""

    def __init__(self, reason: str, detail: str = ""):
        super().__init__(detail or reason)
        self.reason = reason
        self.detail = detail or reason


def build_polygon(points: Sequence[tuple[float, float]]) -> Polygon:
    """Build a validated polygon, or raise ZoneInvalid."""
    pts = [(float(x), float(y)) for x, y in points]
    if len(pts) > 1 and pts[0] == pts[-1]:
        pts = pts[:-1]  #Drop an explicit closing point
    if not MIN_POINTS <= len(pts) <= MAX_POINTS:
        raise ZoneInvalid("point_count", f"A zone needs {MIN_POINTS} to {MAX_POINTS} points.")
    if any(not (0.0 <= x <= 1.0 and 0.0 <= y <= 1.0) for x, y in pts):
        raise ZoneInvalid("out_of_range", "Zone coordinates must be between 0 and 1.")
    poly = Polygon(pts)
    if not poly.is_valid:
        raise ZoneInvalid("self_intersecting", f"Zone polygon is not valid: {explain_validity(poly)}.")
    if poly.area <= MIN_AREA:
        raise ZoneInvalid("too_small", "Zone polygon is too small.")
    return poly


def anchor_point(x1: float, y1: float, x2: float, y2: float, width: int, height: int) -> tuple[float, float]:
    """Bottom-center of a pixel box, normalized by the source frame size (OQ-3)."""
    _ = y1
    return ((x1 + x2) / 2.0 / width, y2 / height)


def to_pixels(point: tuple[float, float], width: int, height: int) -> tuple[float, float]:
    """Normalized point to pixel coordinates."""
    return (point[0] * width, point[1] * height)


def to_normalized(point: tuple[float, float], width: int, height: int) -> tuple[float, float]:
    """Pixel point to normalized coordinates."""
    return (point[0] / width, point[1] / height)


def is_inside(poly: Polygon, point: tuple[float, float]) -> bool:
    """True when the point is inside the polygon or on its boundary."""
    return bool(poly.covers(Point(point)))
