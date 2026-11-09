"""
#############################################################################
### Agent contexts
###
### @file contexts.py
### @author Sebastian Russo
### @date 2026
#############################################################################

Typed, structured input for each runtime agent. Contexts hold values only: no bytes, no
base64, no file paths, no images. User-entered text (session name, location, zone name) is
data inside the context and is sanitized; it is never placed in a system prompt.
"""

#Native imports
import re
from typing import Optional

#Third-party imports
from pydantic import BaseModel, ConfigDict, Field, field_validator

from src.investigation.views import EventView, FrameSample, RuleView
from src.llm.grounding import AllowedReferences

_CONTROL = re.compile(r"[\x00-\x1f\x7f]+")
USER_TEXT_LIMIT = 120


def clean_user_text(value: str) -> str:
    """Strip control characters, collapse whitespace and cap the length."""
    return " ".join(_CONTROL.sub(" ", value).split())[:USER_TEXT_LIMIT]


class Context(BaseModel):
    """Common fields of every agent context."""

    model_config = ConfigDict(extra="forbid", frozen=True)

    incident_id: str
    run_id: str
    track_id: Optional[int] = None
    session_name: str = ""
    camera_id: str = ""
    rules: list[RuleView]
    events: list[EventView]
    allowed: dict = Field(default_factory=dict)  #Serialized AllowedReferences (see allowed_references())

    @field_validator("session_name", "camera_id")
    @classmethod
    def _sanitize(cls, value: str) -> str:
        return clean_user_text(value)

    def allowed_references(self) -> AllowedReferences:
        """The references an agent may cite."""
        return AllowedReferences(
            event_ids=frozenset(self.allowed.get("event_ids", [])),
            track_ids=frozenset(self.allowed.get("track_ids", [])),
            display_times=frozenset(self.allowed.get("display_times", [])),
            seconds_values=tuple(self.allowed.get("seconds_values", [])),
            frame_numbers=frozenset(self.allowed.get("frame_numbers", [])),
        )


class VisionContext(Context):
    """Samples of the incident window plus run-level counters."""

    samples: list[FrameSample]
    frames_failed: int = 0


class BehaviorContext(Context):
    """Ordered incident events plus the vision quality notes."""

    evidence_quality: str = "unknown"
    vision_uncertainties: list[str] = Field(default_factory=list)


class RiskContext(Context):
    """Rule data and the earlier findings' structured output."""

    evidence_quality: str = "unknown"
    behavior_summary: Optional[str] = None
    behavior_failed: bool = False
    vision_failed: bool = False
    recommended_by_vision: Optional[str] = None
    verdict: str = "unavailable"  #Automated check of a candidate (confirmed, not_confirmed, inconclusive, unavailable)


class InvestigatorContext(Context):
    """Everything the Investigator needs. ``track_events`` hold the track's start and end events."""

    title: str
    location: str = ""
    track_events: list[EventView]
    samples: list[FrameSample]
    available_frames: list[int]
    uncertainties: list[str]
    gap_flagged: bool = False
    priority: Optional[str] = None
    policy_id: Optional[str] = None
    priority_basis: Optional[str] = None
    behavior_summary: Optional[str] = None


def build_allowed(events: list[EventView], rules: list[RuleView], extra_seconds: list[float] | None = None,
                  frame_numbers: list[int] | None = None) -> dict:
    """Serialized allowed references from the incident's own data."""
    seconds = [v for r in rules for v in (r.threshold_seconds, r.measured_seconds) if v is not None]
    seconds += [float(e.attributes[k]) for e in events for k in ("dwell_seconds", "threshold_seconds")
                if k in e.attributes]
    seconds += extra_seconds or []
    return {
        "event_ids": sorted({e.event_id for e in events}),
        "track_ids": sorted({e.track_id for e in events if e.track_id is not None}),
        "display_times": sorted({e.display_time for e in events}),
        "seconds_values": sorted(set(round(s, 3) for s in seconds)),
        "frame_numbers": sorted(set(frame_numbers or []) | {e.frame_number for e in events}),
    }
