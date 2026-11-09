"""
#############################################################################
### Perception types
###
### @file types.py
### @author Sebastian Russo
### @date 2026
#############################################################################

Plain data types and protocols for detectors and trackers. The pipeline only sees
these protocols, so models can be swapped without touching it. Boxes are in source
pixels. Faces and plates are never detections (see models/registry.py).
"""

#Native imports
from dataclasses import dataclass, replace
from typing import Optional, Protocol

#Third-party imports
import numpy as np

from src.models.enums import ObjectGroup
from src.redaction.types import PixelBox


@dataclass(frozen=True)
class Detection:
    """One detected object in one frame."""

    box: PixelBox
    confidence: float
    class_name: str
    object_group: ObjectGroup
    source_detector: str
    track_id: Optional[int] = None
    #Position facts added by association (see perception/association.py). Never statements about a person.
    attached_to: Optional[dict] = None
    overlaps_track_id: Optional[int] = None

    def with_track(self, track_id: Optional[int]) -> "Detection":
        """Copy with a track ID."""
        return replace(self, track_id=track_id)


class Detector(Protocol):
    """A detector adapter."""

    name: str
    model: str
    groups: list[ObjectGroup]
    every_n_frames: int
    available: bool
    reason: Optional[str]

    def detect(self, image_bgr: np.ndarray, frame_number: int, min_confidence: float,
               person_boxes: Optional[list[PixelBox]] = None) -> list[Detection]:
        """Detect objects. Boxes are in the image's pixel coordinates. `person_boxes` enable person-gated crops."""


class Tracker(Protocol):
    """Assigns anonymous track IDs within one run. IDs are never linked to identities."""

    def update(self, detections: list[Detection], frame_number: int) -> list[Detection]:
        """Return the detections that have a confirmed track ID, with the ID set."""
