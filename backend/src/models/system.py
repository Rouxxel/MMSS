"""
#############################################################################
### System, stats, detectors, scenarios, live status, and auth contracts
###
### @file system.py
### @author Sebastian Russo
### @date 2026
#############################################################################

Small response models for the supporting endpoints. ``SystemInfo`` returns flags
and names only, never keys, URLs, or tokens.
"""

#Native imports
from typing import Literal, Optional

#Third-party imports
from pydantic import AwareDatetime, Field, SecretStr

#Other files imports
from src.models.base import MmssModel
from src.models.enums import ObjectGroup, SourceStatus
from src.models.id_types import IncidentId, RunId, SourceId
from src.models.run import RedactionStats
from src.models.zone import ZoneInput

"""HEALTH AND SYSTEM-----------------------------------------------------------"""
class HealthResponse(MmssModel):
    status: Literal["ok", "degraded"]
    db: Literal["ok", "error"]
    worker_heartbeat_age_seconds: Optional[float] = Field(default=None, ge=0)
    live_enabled: bool
    redaction_ready: bool


class DetectorInfo(MmssModel):
    name: str
    groups: list[ObjectGroup]
    model: str
    available: bool
    reason: Optional[str] = None
    every_n_frames: int = Field(ge=1)


class DetectorList(MmssModel):
    items: list[DetectorInfo]


class SystemDefaults(MmssModel):
    sampling_fps: float
    confidence_threshold: float


class SystemLimits(MmssModel):
    max_upload_mb: int
    max_video_seconds: int


class SystemRedaction(MmssModel):
    face_model: str
    plate_mode: Literal["model", "fallback"]


class SystemInfo(MmssModel):
    version: str
    tracker: str
    detectors: list[DetectorInfo]
    llm_enabled: bool
    llm_model: Optional[str] = None
    vlm_enabled: bool
    vlm_model: Optional[str] = None
    live_enabled: bool
    redaction: SystemRedaction
    webhook_configured: bool
    retention_days: int
    policy_version: str
    defaults: SystemDefaults
    limits: SystemLimits


"""STATS AND SCENARIOS-----------------------------------------------------------"""
class ActivityItem(MmssModel):
    type: str
    incident_id: Optional[IncidentId] = None
    at: AwareDatetime


class Stats(MmssModel):
    sessions: int = Field(ge=0)
    videos_processed: int = Field(ge=0)
    events: int = Field(ge=0)
    incidents_awaiting_review: int = Field(ge=0)
    active_runs: int = Field(ge=0)
    live_runs: int = Field(ge=0)
    active_alerts: int = Field(ge=0)
    recent_activity: list[ActivityItem]


class ScenarioPreset(MmssModel):
    scenario_id: str
    name: str
    description: str
    zones: list[ZoneInput]


class ScenarioList(MmssModel):
    items: list[ScenarioPreset]


"""LIVE AND AUTH-----------------------------------------------------------"""
class LiveSourceHealth(MmssModel):
    source_id: SourceId
    status: SourceStatus
    last_frame_age_seconds: Optional[float] = Field(default=None, ge=0)


class LiveCounts(MmssModel):
    detections: int = Field(ge=0)
    events: int = Field(ge=0)
    incidents: int = Field(ge=0)
    active_alerts: int = Field(ge=0)


class LiveStatus(MmssModel):
    run_id: RunId
    source: LiveSourceHealth
    elapsed_seconds: float = Field(ge=0)
    fps: float = Field(ge=0)
    dropped_frames: int = Field(ge=0)
    redaction: RedactionStats
    counts: LiveCounts
    last_sequence: int = Field(ge=0)


class LoginRequest(MmssModel):
    token: SecretStr = Field(min_length=1, max_length=512)


class AuthMe(MmssModel):
    required: bool
    signed_in: bool
