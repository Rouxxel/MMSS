"""
#############################################################################
### Session contracts
###
### @file session.py
### @author Sebastian Russo
### @date 2026
#############################################################################

A simulation session groups a video (or a live source), zones, runs, and
incidents. The ``*Base`` / ``*Create`` / entity / ``*Response`` split is used
throughout: ``SessionCreate`` is what a client sends, ``Session`` is the stored record,
``SessionSummary`` and ``SessionDetail`` are responses.
"""

#Native imports
from typing import Optional

#Third-party imports
from pydantic import AwareDatetime, Field

#Other files imports
from src.models.base import MmssModel, SchemaVersion
from src.models.enums import SessionSourceType, SessionStatus
from src.models.id_types import RunId, SessionId, SourceId
from src.models.run import AnalysisRun
from src.models.video import Video
from src.models.zone import Zone

"""SESSION MODELS-----------------------------------------------------------"""
class SessionBase(MmssModel):
    name: str = Field(min_length=1, max_length=120)
    camera_id: str = Field(pattern=r"^[A-Za-z0-9_-]{1,40}$")
    location: str = Field(default="", max_length=200)
    #Display only. Never used in rule evaluation.
    simulated_start_time: Optional[AwareDatetime] = None


class SessionCreate(SessionBase):
    source_type: SessionSourceType = SessionSourceType.FILE
    #Required when source_type is live
    source_id: Optional[SourceId] = None


class Session(SessionBase):
    schema_version: SchemaVersion = "1.0"
    session_id: SessionId
    status: SessionStatus
    source_type: SessionSourceType
    source_id: Optional[SourceId] = None
    latest_run_id: Optional[RunId] = None
    created_at: AwareDatetime
    updated_at: AwareDatetime


class SessionSummary(Session):
    incident_count: int = Field(ge=0)
    awaiting_review_count: int = Field(ge=0)


class SessionList(MmssModel):
    items: list[SessionSummary]
    next_cursor: Optional[str] = None


class SessionDetail(MmssModel):
    session: Session
    video: Optional[Video] = None
    zones: list[Zone]
    latest_run: Optional[AnalysisRun] = None
