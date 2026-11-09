"""
#############################################################################
### Redaction types
###
### @file types.py
### @author Sebastian Russo
### @date 2026
#############################################################################

`RedactedFrame` is the only image type that may be stored, served, cached or sent
to a model. It can only be created by the redactor (module-private token). Boxes
are plain pixel rectangles and are never persisted for faces or plates.
"""

#Native imports
from dataclasses import dataclass, field
from datetime import datetime
from typing import Optional

#Third-party imports
import numpy as np

_TOKEN = object()  #Module-private. Only src/redaction/redactor.py imports it.


@dataclass(frozen=True)
class PixelBox:
    """Rectangle in source pixels (x1 < x2, y1 < y2)."""

    x1: float
    y1: float
    x2: float
    y2: float


@dataclass(frozen=True)
class RedactedFrame:
    """A frame whose faces and plates are already pixelated."""

    image: np.ndarray = field(repr=False)
    frame_number: int
    timestamp_seconds: float
    captured_at: Optional[datetime] = None
    _token: object = field(default=None, repr=False)

    def __post_init__(self) -> None:
        if self._token is not _TOKEN:
            raise TypeError("RedactedFrame can only be created by Redactor.apply()")


def require_redacted(obj: object) -> RedactedFrame:
    """Return ``obj`` if it is a RedactedFrame, otherwise raise TypeError."""
    if not isinstance(obj, RedactedFrame):
        raise TypeError("a RedactedFrame is required here")
    return obj


@dataclass(frozen=True)
class RedactionResult:
    """A redacted frame plus counts. Coordinates of faces and plates are not kept."""

    frame: RedactedFrame
    faces: int
    plates: int
