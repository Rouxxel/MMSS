"""
#############################################################################
### Event contracts
###
### @file event.py
### @author Sebastian Russo
### @date 2026
#############################################################################

Structured, timestamped events produced by the deterministic part of the
pipeline. ``sequence`` is numbered per run at release time by the event emitter.
"""

#Native imports
from typing import Any, Optional

#Third-party imports
from pydantic import AwareDatetime, Field

#Other files imports
from src.models.base import Confidence, MmssModel, SchemaVersion
from src.models.common import FrameRef
from src.models.enums import EventType, ObjectGroup, RunStatus
from src.models.id_types import EventId, RunId, SessionId, ZoneId

"""EVENT MODELS-----------------------------------------------------------"""
class Event(MmssModel):
    schema_version: SchemaVersion = "1.0"
    event_id: EventId
    run_id: RunId
    session_id: SessionId
    camera_id: str
    sequence: int = Field(ge=1)
    event_type: EventType
    video_timestamp_seconds: float = Field(ge=0)
    captured_at: Optional[AwareDatetime] = None
    frame_number: int = Field(ge=0)
    track_id: Optional[int] = Field(default=None, ge=0)
    object_type: ObjectGroup
    class_name: str
    zone_id: Optional[ZoneId] = None
    confidence: Confidence
    #Attributes by event type are listed in DATA_CONTRACTS.md section 3.7 and 5.2
    attributes: dict[str, Any] = Field(default_factory=dict)
    evidence_frames: list[FrameRef] = Field(default_factory=list)


class EventList(MmssModel):
    items: list[Event]
    last_sequence: int = Field(ge=0)
    run_status: RunStatus
