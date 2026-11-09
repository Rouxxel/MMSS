"""
#############################################################################
### Hold buffer
###
### @file hold.py
### @author Sebastian Russo
### @date 2026
#############################################################################

Keeps the redaction boxes of the last N sampled frames and applies them all, so a
detector miss on one frame does not expose a face that was blurred a moment ago.
Only rectangles are held, never pixels.
"""

#Native imports
from collections import deque

from src.redaction.types import PixelBox


class HoldBuffer:
    """Merges the current boxes with those of the previous ``hold_frames`` frames."""

    def __init__(self, hold_frames: int):
        self._history: deque[list[PixelBox]] = deque(maxlen=max(0, hold_frames))

    def merge(self, current: list[PixelBox]) -> list[PixelBox]:
        """Boxes to apply now: current plus the held ones. Then remember the current boxes."""
        merged = list(current)
        for previous in self._history:
            merged.extend(previous)
        if self._history.maxlen:
            self._history.append(list(current))
        return merged

    def clear(self) -> None:
        """Forget all held boxes (new run)."""
        self._history.clear()
