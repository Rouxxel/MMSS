"""
#############################################################################
### Timeline
###
### @file timeline.py
### @author Sebastian Russo
### @date 2026
#############################################################################

Builds the incident timeline from events with fixed description templates per event
type. The timeline is deterministic: no model writes or changes it.
"""

#Native imports
from typing import Optional

from src.investigation.views import OBJECT_PHRASES, EventView, format_time

BEFORE_ENTRY_SECONDS = 30.0  #track_started is included when it is within 30 s before the entry
AFTER_EXIT_SECONDS = 10.0    #track_ended is included when it is within 10 s after the exit


def describe(event: EventView) -> str:
    """Fixed description for one event."""
    track = f"Anonymous track #{event.track_id}"
    zone = event.zone_name or "the configured zone"
    attrs = event.attributes
    kind = event.event_type
    if kind == "track_started":
        return f"{track} first appeared."
    if kind == "zone_entry":
        return f"{track} entered {zone}."
    if kind == "zone_dwell_threshold_exceeded":
        return f"{track} remained in {zone} beyond the {float(attrs.get('threshold_seconds', 0)):.1f} s threshold."
    if kind == "zone_exit":
        dwell = float(attrs.get("dwell_seconds", 0))
        reason = attrs.get("reason")
        if reason == "track_lost":
            return f"The track was lost at {event.display_time}; the exit time is unknown (stay of at least {dwell:.1f} s)."
        if reason == "video_end":
            return f"The video ended while anonymous track #{event.track_id} was still in {zone} ({dwell:.1f} s)."
        return f"{track} left {zone} after {dwell:.1f} s."
    if kind == "candidate_detected":
        phrase = OBJECT_PHRASES.get(event.object_type or "", "object")
        return f"A possible {phrase} was detected (confidence {event.confidence:.2f})."
    if kind == "candidate_cleared":
        phrase = OBJECT_PHRASES.get(event.object_type or "", "object")
        if attrs.get("reason") == "run_ended":
            return f"The video ended while the {phrase} was still detected."
        return f"The {phrase} was no longer detected."
    if kind == "track_ended":
        if attrs.get("reason") == "video_end":
            return f"{track} was still present when the video ended."
        return f"{track} was no longer detected."
    return f"{track}: {kind.replace('_', ' ')}."


def build_timeline(incident_events: list[EventView], track_events: list[EventView]) -> list[tuple[EventView, str]]:
    """Incident events in sequence order, plus the track's start and end when they are close enough."""
    if not incident_events:
        return []
    entry = min(e.timestamp for e in incident_events)
    exit_ = max(e.timestamp for e in incident_events)
    selected: dict[str, EventView] = {e.event_id: e for e in incident_events}
    for event in track_events:
        if event.event_type == "track_started" and 0 <= entry - event.timestamp <= BEFORE_ENTRY_SECONDS:
            selected[event.event_id] = event
        if event.event_type == "track_ended" and 0 <= event.timestamp - exit_ <= AFTER_EXIT_SECONDS:
            selected[event.event_id] = event
    order = {"track_started": 0, "candidate_detected": 1, "zone_entry": 1, "zone_dwell_threshold_exceeded": 2,
             "zone_exit": 3, "candidate_cleared": 3, "track_ended": 4}
    ordered = sorted(selected.values(), key=lambda e: (round(e.timestamp, 3), order.get(e.event_type, 9), e.event_id))
    return [(e, describe(e)) for e in ordered]


def exit_phrase(exit_event: Optional[EventView]) -> str:
    """How the stay ended, for templates: 'left' or 'was last observed'."""
    if exit_event is None or exit_event.attributes.get("reason") == "left_zone":
        return "left"
    return "was last observed"


__all__ = ["build_timeline", "describe", "exit_phrase", "format_time"]
