"""
#############################################################################
### Incident report contract
###
### @file report.py
### @author Sebastian Russo
### @date 2026
#############################################################################

The structured report of one incident (DATA_CONTRACTS.md section 3.10). Timeline
descriptions come from fixed templates. The ``limitations`` text is a fixed
string.
"""

#Native imports
from typing import Optional

#Third-party imports
from pydantic import AwareDatetime, Field

#Other files imports
from src.models.base import MmssModel, SchemaVersion, ShortText
from src.models.enums import AgentName, GenerationMethod, ObjectGroup, ReviewPriority, RuleId
from src.models.id_types import EventId, FindingId, IncidentId, ReportId, RunId
from src.models.review import Review
from src.models.verification import Verification

"""REPORT MODELS-----------------------------------------------------------"""
LIMITATIONS_TEXT = (
    "This report describes observable events detected by automated models in video. "
    "It does not establish identity, authorization, or intent. A human reviewer must "
    "verify the evidence before taking any action."
)


class ReportSession(MmssModel):
    name: str
    camera_id: str
    location: str


class ReportSummary(MmssModel):
    text: str = Field(min_length=1, max_length=2000)
    provenance: GenerationMethod


class TimelineEntry(MmssModel):
    video_timestamp_seconds: float = Field(ge=0)
    display_time: str
    event_id: EventId
    description: ShortText


class EvidenceItem(MmssModel):
    run_id: RunId
    frame_number: int = Field(ge=0)
    video_timestamp_seconds: float = Field(ge=0)
    caption: ShortText


class ReportRule(MmssModel):
    rule_id: RuleId
    zone_name: Optional[str] = None
    threshold_seconds: Optional[float] = Field(default=None, ge=0)
    measured_seconds: Optional[float] = Field(default=None, ge=0)
    object_group: Optional[ObjectGroup] = None
    class_name: Optional[str] = None


class ReportFindingRef(MmssModel):
    agent_name: AgentName
    finding_id: FindingId


class IncidentReport(MmssModel):
    schema_version: SchemaVersion = "1.0"
    report_id: ReportId
    incident_id: IncidentId
    generated_at: AwareDatetime
    title: str
    session: ReportSession
    review_priority: Optional[ReviewPriority] = None
    priority_basis: Optional[str] = None
    summary: ReportSummary
    timeline: list[TimelineEntry]
    rules_triggered: list[ReportRule]
    evidence: list[EvidenceItem]
    verification: Optional[Verification] = None
    agent_findings: list[ReportFindingRef]
    uncertainties: list[ShortText]
    limitations: str = LIMITATIONS_TEXT
    human_review: list[Review] = Field(default_factory=list)
