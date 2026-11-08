"""
#############################################################################
### Detection and track contracts
###
### @file detection.py
### @author Sebastian Russo
### @date 2026
#############################################################################

A detection is one box on one sampled frame. ``object_group`` plus ``class_name``
are validated against the class registry, so faces and plates cannot be created
as detections. ``attached_to`` and ``overlaps_track_id`` are position facts only.
"""

#Native imports
from typing import Optional

#Third-party imports
from pydantic import AwareDatetime, Field, model_validator

#Other files imports
from src.models.base import Confidence, MmssModel
from src.models.common import BoundingBox, VideoSize
from src.models.enums import ObjectGroup
from src.models.id_types import DetectionId, RunId
from src.models.registry import FORBIDDEN_CLASS_NAMES, is_valid_class

"""DETECTION MODELS-----------------------------------------------------------"""
class AttachedTo(MmssModel):
    """The host object a hazard label sits on."""

    class_name: str
    confidence: Confidence
    bounding_box: BoundingBox


class DetectionItem(MmssModel):
    """One detection as returned inside a frame window."""

    object_group: ObjectGroup
    class_name: str
    confidence: Confidence
    bounding_box: BoundingBox
    track_id: Optional[int] = Field(default=None, ge=0)
    source_detector: str
    attached_to: Optional[AttachedTo] = None
    overlaps_track_id: Optional[int] = Field(default=None, ge=0)

    @model_validator(mode="after")
    def _registry(self) -> "DetectionItem":
        if self.class_name in FORBIDDEN_CLASS_NAMES:
            raise ValueError("faces and plates are never detections")
        if not is_valid_class(self.object_group, self.class_name):
            raise ValueError(f"class '{self.class_name}' is not allowed for group '{self.object_group}'")
        if self.attached_to is not None and self.object_group != ObjectGroup.HAZARD_LABEL:
            raise ValueError("attached_to is only valid for hazard labels")
        return self


class Detection(DetectionItem):
    """A stored detection."""

    detection_id: DetectionId
    run_id: RunId
    frame_number: int = Field(ge=0)
    video_timestamp_seconds: float = Field(ge=0)
    captured_at: Optional[AwareDatetime] = None


class DetectionFrame(MmssModel):
    """All detections of one analyzed frame. Frames without detections are still listed."""

    frame_number: int = Field(ge=0)
    video_timestamp_seconds: float = Field(ge=0)
    captured_at: Optional[AwareDatetime] = None
    detections: list[DetectionItem]


class DetectionsResponse(MmssModel):
    run_id: RunId
    sampling_fps: float = Field(gt=0)
    video: VideoSize
    frames: list[DetectionFrame]


class Track(MmssModel):
    run_id: RunId
    track_id: int = Field(ge=0)
    object_group: ObjectGroup
    class_name: str
    first_seen_seconds: float = Field(ge=0)
    last_seen_seconds: float = Field(ge=0)
    observed_frames: int = Field(ge=0)
    expected_frames: int = Field(ge=0)
    mean_confidence: Confidence
    min_confidence: Confidence
