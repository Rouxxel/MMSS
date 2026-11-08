"""
#############################################################################
### Incident contracts
###
### @file incident.py
### @author Sebastian Russo
### @date 2026
#############################################################################

An incident groups the events behind one triggered rule. Its title comes from a
fixed template. Its priority comes from policy-v2 over structured inputs, never
from model text.
"""

#Native imports
from typing import Literal, Optional

#Third-party imports
from pydantic import AwareDatetime, Field

#Other files imports
from src.models.alert import Alert
from src.models.base import Confidence, MmssModel, SchemaVersion, ShortText
from src.models.common import FrameRef
from src.models.enums import GenerationMethod, IncidentStatus, ObjectGroup, ReviewPriority, RuleId
from src.models.event import Event
from src.models.finding import AgentFinding
from src.models.id_types import (
    AlertId, EventId, IncidentId, RunId, SessionId, VerificationId, ZoneId,
)
from src.models.review import Review
from src.models.verification import Verification

"""INCIDENT MODELS-----------------------------------------------------------"""
class RuleTriggered(MmssModel):
    rule_id: RuleId
    zone_id: Optional[ZoneId] = None
    zone_name: Optional[str] = None
    threshold_seconds: Optional[float] = Field(default=None, ge=0)
    measured_seconds: Optional[float] = Field(default=None, ge=0)
    #Candidate rules
    object_group: Optional[ObjectGroup] = None
    class_name: Optional[str] = None
    peak_confidence: Optional[Confidence] = None
    confirmations: Optional[int] = Field(default=None, ge=0)


class Incident(MmssModel):
    schema_version: SchemaVersion = "1.0"
    incident_id: IncidentId
    run_id: RunId
    session_id: SessionId
    camera_id: str
    title: str = Field(min_length=1, max_length=200)
    rules_triggered: list[RuleTriggered] = Field(min_length=1)
    track_id: Optional[int] = Field(default=None, ge=0)
    zone_id: Optional[ZoneId] = None
    start_seconds: float = Field(ge=0)
    end_seconds: Optional[float] = Field(default=None, ge=0)
    status: IncidentStatus
    review_priority: Optional[ReviewPriority] = None
    priority_policy: Literal["policy-v2"] = "policy-v2"
    priority_provisional: bool = True
    event_ids: list[EventId] = Field(default_factory=list)
    summary: Optional[str] = Field(default=None, max_length=2000)
    summary_provenance: Optional[GenerationMethod] = None
    uncertainties: list[ShortText] = Field(default_factory=list)
    evidence_frames: list[FrameRef] = Field(default_factory=list)
    verification_id: Optional[VerificationId] = None
    alert_id: Optional[AlertId] = None
    created_at: AwareDatetime
    updated_at: AwareDatetime


class IncidentSummary(MmssModel):
    incident_id: IncidentId
    session_id: SessionId
    session_name: str
    camera_id: str
    title: str
    review_priority: Optional[ReviewPriority] = None
    status: IncidentStatus
    start_seconds: float = Field(ge=0)
    end_seconds: Optional[float] = Field(default=None, ge=0)
    short_explanation: str
    created_at: AwareDatetime


class IncidentList(MmssModel):
    items: list[IncidentSummary]
    next_cursor: Optional[str] = None


class IncidentDetail(MmssModel):
    incident: Incident
    events: list[Event]
    findings: list[AgentFinding]
    verifications: list[Verification]
    alerts: list[Alert]
    reviews: list[Review]
    report_available: bool
