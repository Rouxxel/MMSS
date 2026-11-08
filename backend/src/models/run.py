"""
#############################################################################
### Analysis run contracts
###
### @file run.py
### @author Sebastian Russo
### @date 2026
#############################################################################

A run is one execution of the pipeline on a session (a file or a live stream). It
stores a frozen copy of the configuration it used, so later changes never alter
past results. The redaction statistics hold counts only, never coordinates.
"""

#Native imports
from typing import Literal, Optional

#Third-party imports
from pydantic import AwareDatetime, Field, field_validator

#Other files imports
from src.models.base import MmssModel, SchemaVersion
from src.models.enums import ObjectGroup, ReviewPriority, RunMode, RunStatus
from src.models.id_types import RunId, SessionId
from src.models.zone import Zone

"""CONFIG SNAPSHOT-----------------------------------------------------------"""
def _check_thresholds(value: Optional[dict[str, float]]) -> Optional[dict[str, float]]:
    if value is None:
        return value
    valid_groups = {group.value for group in ObjectGroup}
    for key, threshold in value.items():
        if key not in valid_groups:
            raise ValueError(f"unknown object group '{key}'")
        if not 0.05 <= threshold <= 0.95:
            raise ValueError("thresholds must be between 0.05 and 0.95")
    return value


class DetectorBankEntry(MmssModel):
    name: str
    model: str
    groups: list[ObjectGroup]
    every_n_frames: int = Field(ge=1)
    weights_sha256: Optional[str] = None


class RedactionConfig(MmssModel):
    face_model: str
    plate_mode: Literal["model", "fallback"]
    padding: float = Field(ge=0, le=1)
    hold_frames: int = Field(ge=0)


class VerificationConfig(MmssModel):
    crop_redetect: bool
    vlm_enabled: bool
    vlm_model: Optional[str] = None


class AlertsConfig(MmssModel):
    min_priority: ReviewPriority = ReviewPriority.MEDIUM
    webhook_enabled: bool = False


class RunConfig(MmssModel):
    sampling_fps: float = Field(ge=0.5)
    confidence_threshold: float = Field(ge=0.05, le=0.95)
    thresholds: dict[str, float] = Field(default_factory=dict)
    entry_confirm_frames: int = Field(ge=1)
    exit_confirm_frames: int = Field(ge=1)
    track_lost_timeout_seconds: float = Field(gt=0)
    confirm_k: int = Field(ge=1)
    confirm_m: int = Field(ge=1)
    clear_after_seconds: float = Field(gt=0)
    zones: list[Zone] = Field(default_factory=list)
    detector_bank: list[DetectorBankEntry] = Field(default_factory=list)
    tracker: str
    pipeline_version: str
    redaction: RedactionConfig
    verification: VerificationConfig
    alerts: AlertsConfig
    llm_enabled: bool
    llm_model: Optional[str] = None
    policy_version: Literal["policy-v2"] = "policy-v2"

    _thresholds_ok = field_validator("thresholds")(_check_thresholds)


"""RUN STATE-----------------------------------------------------------"""
class RunProgress(MmssModel):
    #Live runs have no total, so frames_total and percent are null
    frames_total: Optional[int] = Field(default=None, ge=0)
    frames_processed: int = Field(ge=0)
    frames_failed: int = Field(ge=0)
    percent: Optional[float] = Field(default=None, ge=0, le=100)
    elapsed_seconds: Optional[float] = Field(default=None, ge=0)
    dropped_frames: int = Field(default=0, ge=0)


class RunCounts(MmssModel):
    detections: int = Field(ge=0)
    events: int = Field(ge=0)
    incidents: int = Field(ge=0)


class RedactionStats(MmssModel):
    """Counts only. Faces and plates are never stored."""

    frames_redacted: int = Field(ge=0)
    frames_dropped: int = Field(ge=0)
    faces_blurred: int = Field(ge=0)
    plates_blurred: int = Field(ge=0)


class AnalysisRun(MmssModel):
    schema_version: SchemaVersion = "1.0"
    run_id: RunId
    session_id: SessionId
    mode: RunMode
    status: RunStatus
    config: RunConfig
    progress: RunProgress
    counts: RunCounts
    redaction_stats: RedactionStats
    error: Optional[str] = None
    started_at: Optional[AwareDatetime] = None
    finished_at: Optional[AwareDatetime] = None


class AnalyzeRequest(MmssModel):
    sampling_fps: Optional[float] = Field(default=None, ge=0.5, le=60)
    confidence_threshold: Optional[float] = Field(default=None, ge=0.05, le=0.95)
    detectors: Optional[list[str]] = Field(default=None, max_length=16)
    thresholds: Optional[dict[str, float]] = None

    _thresholds_ok = field_validator("thresholds")(_check_thresholds)


class RunStatusResponse(MmssModel):
    run_id: RunId
    status: RunStatus
    mode: RunMode
    progress: RunProgress
    current_video_timestamp_seconds: Optional[float] = Field(default=None, ge=0)
    counts: RunCounts
    incidents_pending_analysis: int = Field(ge=0)
    redaction: RedactionStats
    error: Optional[str] = None


class RunList(MmssModel):
    items: list[AnalysisRun]
