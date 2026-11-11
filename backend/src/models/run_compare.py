"""
#############################################################################
### Run comparison contracts
###
### @file run_compare.py
### @author Sebastian Russo
### @date 2026
#############################################################################

Side-by-side comparison of two runs of one session. Everything here is computed by code from the
stored configuration snapshots, events and incidents; no model writes any part of it. Track numbers
are not stable across runs, so incidents are matched by rule, zone and overlapping time.
"""

#Native imports
from typing import Literal, Optional

#Third-party imports
from pydantic import AwareDatetime, Field

#Other files imports
from src.models.base import MmssModel, SchemaVersion
from src.models.enums import IncidentStatus, ReviewPriority, RunStatus
from src.models.id_types import IncidentId, RunId, SessionId
from src.models.run import RunCounts

"""COMPARISON MODELS-----------------------------------------------------------"""
COMPARISON_NOTE = (
    "Track numbers are not stable across runs. Incidents are matched by rule, zone, object and overlapping time. "
    "A difference between runs describes the effect of the configuration; it does not say which run is right."
)


class ComparedRun(MmssModel):
    run_id: RunId
    status: RunStatus
    sampling_fps: float = Field(ge=0)
    confidence_threshold: float = Field(ge=0, le=1)
    finished_at: Optional[AwareDatetime] = None
    counts: RunCounts


class ConfigDifference(MmssModel):
    field: str
    base: str
    other: str


class EventTypeCount(MmssModel):
    event_type: str
    base: int = Field(ge=0)
    other: int = Field(ge=0)


class IncidentBrief(MmssModel):
    incident_id: IncidentId
    title: str
    review_priority: Optional[ReviewPriority] = None
    status: IncidentStatus
    track_id: Optional[int] = None
    start_seconds: float = Field(ge=0)
    end_seconds: Optional[float] = Field(default=None, ge=0)


class IncidentComparison(MmssModel):
    outcome: Literal["same", "priority_changed", "only_in_base", "only_in_other"]
    rule_id: str
    zone_name: Optional[str] = None
    base: Optional[IncidentBrief] = None
    other: Optional[IncidentBrief] = None


class ComparisonSummary(MmssModel):
    same: int = Field(ge=0)
    priority_changed: int = Field(ge=0)
    only_in_base: int = Field(ge=0)
    only_in_other: int = Field(ge=0)


class RunComparison(MmssModel):
    schema_version: SchemaVersion = "1.0"
    session_id: SessionId
    base: ComparedRun
    other: ComparedRun
    config_differences: list[ConfigDifference]
    event_counts: list[EventTypeCount]
    incidents: list[IncidentComparison]
    summary: ComparisonSummary
    note: str = COMPARISON_NOTE
