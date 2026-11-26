"""
#############################################################################
### Detector evaluation metrics
###
### @file metrics.py
### @author MMSS model track
### @date 2026
#############################################################################

Pure metric math for evaluating a detector: box overlap, greedy matching of
detections to labeled boxes, precision, recall, and false alarms per hour.
No I/O, no model, no backend imports, so it is unit tested without any dataset.
"""

#Native imports
from dataclasses import dataclass
from typing import Optional, Sequence

Box = tuple[float, float, float, float]  # x1, y1, x2, y2 in pixels


@dataclass(frozen=True)
class Counts:
    """True positives, false positives and false negatives."""

    tp: int = 0
    fp: int = 0
    fn: int = 0

    def __add__(self, other: "Counts") -> "Counts":
        return Counts(self.tp + other.tp, self.fp + other.fp, self.fn + other.fn)


"""GEOMETRY-----------------------------------------------------------"""
def iou_xyxy(a: Box, b: Box) -> float:
    """Intersection over union of two boxes. 0.0 for degenerate boxes."""
    ix = max(0.0, min(a[2], b[2]) - max(a[0], b[0]))
    iy = max(0.0, min(a[3], b[3]) - max(a[1], b[1]))
    inter = ix * iy
    union = max(0.0, a[2] - a[0]) * max(0.0, a[3] - a[1]) + max(0.0, b[2] - b[0]) * max(0.0, b[3] - b[1]) - inter
    return inter / union if union > 0 else 0.0


"""MATCHING-----------------------------------------------------------"""
def match_detections(detections: Sequence[tuple[Box, float]], truths: Sequence[Box],
                     iou_threshold: float = 0.5, min_confidence: float = 0.0) -> Counts:
    """Greedy one-to-one matching for one image and one class.

    Detections below `min_confidence` are ignored. The rest are visited from highest confidence down.
    Each takes the unmatched truth box with the highest IoU, if that IoU is at least `iou_threshold`.
    """
    kept = sorted((d for d in detections if d[1] >= min_confidence), key=lambda d: -d[1])
    used: set[int] = set()
    tp = 0
    for box, _conf in kept:
        best, best_iou = None, 0.0
        for i, truth in enumerate(truths):
            if i in used:
                continue
            value = iou_xyxy(box, truth)
            if value >= iou_threshold and value > best_iou:
                best, best_iou = i, value
        if best is not None:
            used.add(best)
            tp += 1
    return Counts(tp=tp, fp=len(kept) - tp, fn=len(truths) - tp)


"""RATES-----------------------------------------------------------"""
def precision(counts: Counts) -> Optional[float]:
    """tp / (tp + fp). None when nothing was detected (undefined, not zero)."""
    total = counts.tp + counts.fp
    return counts.tp / total if total else None


def recall(counts: Counts) -> Optional[float]:
    """tp / (tp + fn). None when there are no labeled objects."""
    total = counts.tp + counts.fn
    return counts.tp / total if total else None


def group_events(times_seconds: Sequence[float], max_gap_seconds: float) -> int:
    """Number of alarm events: detection times closer than `max_gap_seconds` belong to one event."""
    events = 0
    previous: Optional[float] = None
    for t in sorted(times_seconds):
        if previous is None or t - previous > max_gap_seconds:
            events += 1
        previous = t
    return events


def false_alarms_per_hour(event_count: int, observed_seconds: float) -> Optional[float]:
    """Events per hour of negative footage. None when no footage was observed."""
    if observed_seconds <= 0:
        return None
    return event_count / (observed_seconds / 3600.0)


def format_rate(value: Optional[float]) -> str:
    """Markdown cell text. Undefined values print as `n/a`."""
    return "n/a" if value is None else f"{value:.3f}"