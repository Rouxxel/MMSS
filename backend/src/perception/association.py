"""
#############################################################################
### Association
###
### @file association.py
### @author Sebastian Russo
### @date 2026
#############################################################################

Pure geometry on pixel boxes. A hazard label is attached to the host object it sits on
when at least 60% of the label is inside that host (the host with the largest share
wins). A weapon-like candidate records the person track whose box it overlaps. That is
a position fact, never a statement about the person.
"""

#Native imports
from typing import Optional, Sequence, TypeVar

from src.redaction.types import PixelBox

MIN_INSIDE_SHARE = 0.6
MIN_PERSON_IOU = 0.02

T = TypeVar("T")


def area(box: PixelBox) -> float:
    """Area of a box (0 for degenerate boxes)."""
    return max(0.0, box.x2 - box.x1) * max(0.0, box.y2 - box.y1)


def intersection(a: PixelBox, b: PixelBox) -> float:
    """Area of the overlap of two boxes."""
    return max(0.0, min(a.x2, b.x2) - max(a.x1, b.x1)) * max(0.0, min(a.y2, b.y2) - max(a.y1, b.y1))


def inside_share(inner: PixelBox, outer: PixelBox) -> float:
    """Fraction of ``inner`` that lies inside ``outer``."""
    inner_area = area(inner)
    return intersection(inner, outer) / inner_area if inner_area > 0 else 0.0


def iou(a: PixelBox, b: PixelBox) -> float:
    """Intersection over union."""
    inter = intersection(a, b)
    union = area(a) + area(b) - inter
    return inter / union if union > 0 else 0.0


def attach_host(label: PixelBox, hosts: Sequence[tuple[T, PixelBox, float]],
                min_share: float = MIN_INSIDE_SHARE) -> Optional[T]:
    """
    Pick the host for a label. ``hosts`` are (item, box, confidence). Highest share wins;
    ties go to the higher confidence, then to the earlier host. None below ``min_share``.
    """
    best: Optional[tuple[float, float, int]] = None
    best_item: Optional[T] = None
    for index, (item, box, confidence) in enumerate(hosts):
        share = inside_share(label, box)
        rank = (share, confidence, -index)
        if share >= min_share and (best is None or rank > best):
            best, best_item = rank, item
    return best_item


def overlapping_person(candidate: PixelBox, persons: Sequence[tuple[int, PixelBox]],
                       min_iou: float = MIN_PERSON_IOU) -> Optional[int]:
    """Track ID of the person box with the largest IoU with the candidate, if any reaches ``min_iou``."""
    best_id: Optional[int] = None
    best = min_iou
    for track_id, box in persons:
        value = iou(candidate, box)
        if value >= best and (best_id is None or value > best):
            best_id, best = track_id, value
    return best_id


def center_key(box: PixelBox, width: int, height: int, cells: int = 20) -> str:
    """Spatial key of a static object: its normalized center rounded to a 1/20 grid."""
    cx = (box.x1 + box.x2) / 2.0 / width
    cy = (box.y1 + box.y2) / 2.0 / height
    return f"{min(cells - 1, int(cx * cells))}:{min(cells - 1, int(cy * cells))}"


def candidate_key(group: str, class_name: str, track_id: Optional[int], box: PixelBox, width: int, height: int) -> str:
    """Identity of a candidate across frames: the track for moving groups, the grid cell for static ones."""
    if track_id is not None:
        return f"{group}:{track_id}"
    return f"{group}:{class_name}:{center_key(box, width, height)}"
