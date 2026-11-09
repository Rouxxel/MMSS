"""
#############################################################################
### Incident rules
###
### @file rules.py
### @author Sebastian Russo
### @date 2026
#############################################################################

Pure logic. Reads released events in sequence order and keeps one draft incident per subject.

Zone rules: `restricted_entry` opens on entry when the zone has `alert_on_entry`;
`prolonged_presence` opens on the dwell event; if both apply to one stay the draft is
upgraded in place. The stay's exit closes the draft.

Candidate rules: `weapon_candidate`, `fire_or_smoke`, `hazard_label` and `animal_presence`
open on `candidate_detected` and close on `candidate_cleared` (or the end of the run).
Dedup key: (rule_id, subject_key, start_event_id).

Titles come from fixed templates. They describe an object candidate, never a person.
"""

#Native imports
from dataclasses import dataclass, field
from typing import Optional

#Other files imports
from src.events.engine import EngineEvent, ZoneSpec
from src.incidents.policy import priority_for
from src.models.enums import EventType

ZONE_TITLES = {
    "restricted_entry": "Entry into configured zone: {zone}",
    "prolonged_presence": "Prolonged presence in configured zone: {zone}",
}

#Which rule a candidate group belongs to
GROUP_TO_RULE = {
    "firearm_candidate": "weapon_candidate", "bladed_candidate": "weapon_candidate",
    "blunt_candidate": "weapon_candidate", "fire": "fire_or_smoke", "smoke": "fire_or_smoke",
    "hazard_label": "hazard_label", "animal": "animal_presence",
}
CANDIDATE_GROUPS = frozenset(GROUP_TO_RULE)

CANDIDATE_TITLES = {
    "firearm_candidate": "Possible firearm-like object", "bladed_candidate": "Possible bladed object",
    "blunt_candidate": "Possible blunt object", "fire": "Flame-like region", "smoke": "Smoke-like region",
}


def candidate_title(group: str, class_name: str, host: Optional[str] = None) -> str:
    """Fixed title for a candidate incident."""
    if group in CANDIDATE_TITLES:
        return CANDIDATE_TITLES[group]
    label = class_name.replace("_", " ")
    if group == "hazard_label":
        return f"Hazard label: {label} on {host.replace('_', ' ')}" if host else f"Hazard label: {label}"
    return f"Animal detected: {label}"


@dataclass
class IncidentDraft:
    """An incident as the rules see it. The pipeline persists it."""

    rule_ids: list[str]
    subject_key: str
    start_event_id: str
    start_seconds: float
    track_id: Optional[int] = None
    zone_id: Optional[str] = None
    zone_name: Optional[str] = None
    threshold_seconds: Optional[float] = None
    measured_seconds: Optional[float] = None
    object_group: Optional[str] = None
    class_name: Optional[str] = None
    peak_confidence: Optional[float] = None
    confirmations: Optional[int] = None
    host_class: Optional[str] = None
    event_ids: list[str] = field(default_factory=list)
    end_seconds: Optional[float] = None
    status: str = "open"
    review_priority: str = "low"
    policy_id: str = "P-3"
    priority_provisional: bool = True

    @property
    def primary_rule(self) -> str:
        """The strongest rule triggered."""
        return "prolonged_presence" if "prolonged_presence" in self.rule_ids else self.rule_ids[0]

    @property
    def title(self) -> str:
        """Fixed template per primary rule."""
        if self.object_group is not None and self.zone_id is None:
            return candidate_title(self.object_group, self.class_name or "", self.host_class)
        return ZONE_TITLES[self.primary_rule].format(zone=self.zone_name)

    @property
    def entry_event_id(self) -> str:
        """Alias kept for zone incidents: the event that started the stay."""
        return self.start_event_id


@dataclass(frozen=True)
class IncidentChange:
    """Something the pipeline must persist."""

    kind: str  #"opened", "updated" or "closed"
    draft: IncidentDraft


def reprioritize(draft: IncidentDraft) -> None:
    """Provisional priority from structured data only (policy-v2)."""
    priority, policy = priority_for(
        draft.primary_rule, measured=draft.measured_seconds, threshold=draft.threshold_seconds,
        detector_confidence=draft.peak_confidence or 0.0, label_class=draft.class_name,
    )
    draft.review_priority, draft.policy_id = priority, policy


class ZoneIncidentRules:
    """Applies the zone rules to released events."""

    def __init__(self, zones: list[ZoneSpec]):
        self._zones = {z.zone_id: z for z in zones}
        self._drafts: dict[tuple[str, int, str], IncidentDraft] = {}  #(zone, track, entry event) -> draft

    def open_drafts(self) -> list[IncidentDraft]:
        """Drafts whose stay has not ended."""
        return list(self._drafts.values())

    def process(self, event: EngineEvent) -> list[IncidentChange]:
        """React to one released event."""
        if event.zone_id is None or event.zone_id not in self._zones:
            return []
        zone = self._zones[event.zone_id]
        changes: list[IncidentChange] = []
        if event.event_type == EventType.ZONE_ENTRY and zone.alert_on_entry:
            draft = self._new_draft(zone, event, event.event_id, "restricted_entry", event.timestamp)
            draft.event_ids.append(event.event_id)
            changes.append(IncidentChange("opened", draft))
        elif event.event_type == EventType.ZONE_DWELL_THRESHOLD_EXCEEDED:
            entry_id = event.attributes["entry_event_id"]
            threshold = event.attributes.get("threshold_seconds")
            draft = self._drafts.get((zone.zone_id, event.track_id, entry_id))
            if draft is None:
                start = round(event.timestamp - float(event.attributes.get("dwell_seconds", 0.0)), 3)
                draft = self._new_draft(zone, event, entry_id, "prolonged_presence", start)
                draft.event_ids.extend([entry_id, event.event_id])
                draft.threshold_seconds = threshold
                draft.measured_seconds = event.attributes.get("dwell_seconds")
                reprioritize(draft)
                changes.append(IncidentChange("opened", draft))
            else:  #Upgrade restricted_entry to prolonged_presence (same incident)
                if "prolonged_presence" not in draft.rule_ids:
                    draft.rule_ids.append("prolonged_presence")
                draft.event_ids.append(event.event_id)
                draft.threshold_seconds = threshold
                draft.measured_seconds = event.attributes.get("dwell_seconds")
                reprioritize(draft)
                changes.append(IncidentChange("updated", draft))
        elif event.event_type == EventType.ZONE_EXIT:
            draft = self._drafts.pop((zone.zone_id, event.track_id, event.attributes["entry_event_id"]), None)
            if draft is not None:
                draft.event_ids.append(event.event_id)
                draft.end_seconds = event.timestamp
                if draft.threshold_seconds is not None:
                    draft.measured_seconds = event.attributes.get("dwell_seconds")
                    reprioritize(draft)
                draft.status = "pending_analysis"
                changes.append(IncidentChange("closed", draft))
        return changes

    def _new_draft(self, zone: ZoneSpec, event: EngineEvent, entry_event_id: str, rule_id: str,
                   start: float) -> IncidentDraft:
        draft = IncidentDraft(
            rule_ids=[rule_id], subject_key=f"{zone.zone_id}:{event.track_id}", start_event_id=entry_event_id,
            start_seconds=start, track_id=event.track_id, zone_id=zone.zone_id, zone_name=zone.name,
        )
        reprioritize(draft)
        self._drafts[(zone.zone_id, event.track_id, entry_event_id)] = draft
        return draft


class CandidateIncidentRules:
    """Opens an incident when a candidate is confirmed and closes it when the candidate is cleared."""

    def __init__(self) -> None:
        self._drafts: dict[str, IncidentDraft] = {}  #subject_key -> open draft

    def process(self, event: EngineEvent) -> list[IncidentChange]:
        """React to one released event."""
        if event.event_type == EventType.CANDIDATE_DETECTED:
            rule = GROUP_TO_RULE.get(event.object_group)
            if rule is None or event.subject_key in self._drafts:
                return []
            attached = event.attributes.get("attached_to") or {}
            draft = IncidentDraft(
                rule_ids=[rule], subject_key=event.subject_key, start_event_id=event.event_id,
                start_seconds=event.timestamp, track_id=event.track_id, object_group=event.object_group,
                class_name=event.class_name, peak_confidence=event.attributes.get("peak_confidence"),
                confirmations=event.attributes.get("confirmations"), host_class=attached.get("class_name"),
                event_ids=[event.event_id],
            )
            reprioritize(draft)
            self._drafts[event.subject_key] = draft
            return [IncidentChange("opened", draft)]
        if event.event_type == EventType.CANDIDATE_CLEARED:
            draft = self._drafts.pop(event.subject_key, None)
            if draft is None:
                return []
            draft.event_ids.append(event.event_id)
            draft.end_seconds = event.timestamp
            draft.peak_confidence = event.attributes.get("peak_confidence", draft.peak_confidence)
            reprioritize(draft)
            draft.status = "pending_analysis"
            return [IncidentChange("closed", draft)]
        return []
