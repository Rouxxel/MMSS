"""
#############################################################################
### Candidate incident helpers
###
### @file candidates.py
### @author Sebastian Russo
### @date 2026
#############################################################################

Shared helpers for candidate incidents (weapon-like object, fire or smoke, hazard label,
animal): rule detection, fixed wording, and the candidate-specific signals of the Vision
agent. Wording describes a detector label about an object. It never describes a person.
"""

#Native imports
from typing import Optional

from src.agents import templates
from src.investigation.views import EventView, FrameSample, RuleView, format_time

CANDIDATE_RULES = ("weapon_candidate", "fire_or_smoke", "hazard_label", "animal_presence")
SMALL_BOX_PIXELS = 32
LOW_PEAK = 0.6
MIN_EXTRA_CONFIRMATIONS = 2  #Fewer than k + 2 confirming frames is flagged


def is_candidate(rules: list[RuleView]) -> bool:
    """True when the incident comes from a candidate rule."""
    return bool(rules) and rules[0].rule_id in CANDIDATE_RULES


def candidate_events(events: list[EventView]) -> tuple[Optional[EventView], Optional[EventView]]:
    """The detected and cleared events of a candidate incident."""
    detected = next((e for e in events if e.event_type == "candidate_detected"), None)
    cleared = next((e for e in events if e.event_type == "candidate_cleared"), None)
    return detected, cleared


def phrase(rule: RuleView) -> str:
    """'firearm-like object', 'flame-like region' ..."""
    return templates.OBJECT_PHRASES.get(rule.object_group or "", "object")


def placement_text(events: list[EventView]) -> str:
    """Position facts about the candidate: the host object it sits on, or the person box it overlaps."""
    detected, _ = candidate_events(events)
    attrs = (detected.attributes if detected else None) or {}
    attached = attrs.get("attached_to") or {}
    text = ""
    if attached:
        text = f", on a {attached.get('class_name', 'host object').replace('_', ' ')}"
    if attrs.get("overlaps_track_id") is not None:
        text = f", overlapping the box of anonymous track #{attrs['overlaps_track_id']}"
    return text


def behavior_text(rule: RuleView, events: list[EventView], track_id: Optional[int]) -> str:
    """Fixed neutral description of the candidate's presence."""
    detected, cleared = candidate_events(events)
    start, end = detected.timestamp, cleared.timestamp
    fields = dict(
        phrase=phrase(rule), subject=f" (anonymous track #{track_id})" if track_id is not None else "",
        start_time=format_time(start), end_time=format_time(end), duration=f"{end - start:.1f}",
        confidence=f"{rule.peak_confidence or 0:.2f}", class_name=(rule.class_name or "").replace("_", " "),
        placement="",
    )
    fields["placement"] = placement_text(events)
    template = templates.BEHAVIOR_CANDIDATE_ANIMAL if rule.rule_id == "animal_presence" else templates.BEHAVIOR_CANDIDATE
    return template.format(**fields)


def vision_signals(rule: RuleView, samples: list[FrameSample], confirmations: Optional[int], k: int = 3) -> list[str]:
    """Candidate-specific uncertainties: small box, low peak confidence, few confirmations."""
    out: list[str] = []
    observed = [s for s in samples if s.observed and s.box_height is not None]
    if observed and sum(1 for s in observed if s.box_height < SMALL_BOX_PIXELS) > len(observed) / 2:
        out.append(templates.UNCERTAINTY_SMALL_BOX)
    if rule.peak_confidence is not None and rule.peak_confidence < LOW_PEAK:
        out.append(templates.UNCERTAINTY_LOW_PEAK)
    seen = sum(1 for s in samples if s.observed)
    if seen < k + MIN_EXTRA_CONFIRMATIONS:
        out.append(templates.UNCERTAINTY_FEW_CONFIRMATIONS.format(count=seen))
    return out


def fixed_statement(rule: RuleView) -> str:
    """The fixed uncertainty every candidate report carries."""
    return templates.UNCERTAINTY_ANIMAL if rule.rule_id == "animal_presence" else templates.UNCERTAINTY_CANDIDATE_RELIABILITY
