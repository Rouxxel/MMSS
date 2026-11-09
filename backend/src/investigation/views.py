"""
#############################################################################
### Investigation views
###
### @file views.py
### @author Sebastian Russo
### @date 2026
#############################################################################

Plain, pre-formatted data about one incident. Times are formatted by code (`format_time`),
never by an agent. These models hold structured values only: no bytes, no file paths.
"""

#Native imports
from typing import Any, Optional

#Third-party imports
from pydantic import BaseModel, ConfigDict, Field


#Neutral names of candidate object groups (a detector label about an object, never about a person)
OBJECT_PHRASES = {
    "firearm_candidate": "firearm-like object", "bladed_candidate": "bladed object",
    "blunt_candidate": "blunt object", "fire": "flame-like region", "smoke": "smoke-like region",
    "hazard_label": "hazard label", "animal": "animal",
}


def format_time(seconds: float) -> str:
    """Display time `mm:ss.s`, or `h:mm:ss.s` from one hour on."""
    tenths = int(round(max(seconds, 0.0) * 10))
    hours, rest = divmod(tenths, 36000)
    minutes, rest = divmod(rest, 600)
    secs = rest / 10.0
    if hours:
        return f"{hours}:{minutes:02d}:{secs:04.1f}"
    return f"{minutes:02d}:{secs:04.1f}"


class View(BaseModel):
    """Base for views: immutable, no unknown fields."""

    model_config = ConfigDict(extra="forbid", frozen=True)


class EventView(View):
    """An event as an agent sees it."""

    event_id: str
    event_type: str
    timestamp: float
    display_time: str
    frame_number: int
    track_id: Optional[int] = None
    zone_id: Optional[str] = None
    zone_name: Optional[str] = None
    confidence: float
    attributes: dict[str, Any] = Field(default_factory=dict)
    object_type: Optional[str] = None
    class_name: Optional[str] = None


class RuleView(View):
    """A triggered rule with its configured and measured values."""

    rule_id: str
    zone_name: Optional[str] = None
    threshold_seconds: Optional[float] = None
    measured_seconds: Optional[float] = None
    #Candidate rules
    object_group: Optional[str] = None
    class_name: Optional[str] = None
    peak_confidence: Optional[float] = None
    confirmations: Optional[int] = None


class FrameSample(View):
    """One sampled frame inside the incident window and whether the track was seen in it."""

    frame_number: int
    timestamp: float
    observed: bool
    confidence: Optional[float] = None
    boundary_distance: Optional[float] = None  #Normalized distance of the anchor to the zone edge
    box_height: Optional[float] = None  #Pixels (candidate incidents)
    box_height: Optional[float] = None  #Pixels (candidate incidents)
