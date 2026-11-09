"""
#############################################################################
### Incident rules (zone rules)
###
### @file rules.py
### @author Sebastian Russo
### @date 2026
#############################################################################

Pure logic. Reads released events in sequence order and keeps one draft incident per
stay (zone, track, entry event). `restricted_entry` opens on entry when the zone has
`alert_on_entry`; `prolonged_presence` opens on the dwell event. If both apply to one
stay, the draft is upgraded in place (same key, so no duplicate). A stay's exit closes
the draft. Titles come from fixed templates.
"""

#Native imports
from dataclasses import dataclass, field
from typing import Optional

#Other files imports
from src.events.engine import EngineEvent, ZoneSpec
from src.incidents.policy import priority_for
from src.models.enums import EventType

TITLE_TEMPLATES = {
    "restricted_entry": "Entry into configured zone: {zone}",
    "prolonged_presence": "Prolonged presence in configured zone: {zone}",
}


@dataclass
class IncidentDraft:
    """An incident as the rules see it. The pipeline persists it."""

    key: tuple[str, str, int, str]  #(rule_id at creation, zone_id, track_id, entry_event_id)
    zone_id: str
    zone_name: str
    track_id: int
    entry_event_id: str
    start_seconds: float
    rule_ids: list[str] = field(default_factory=list)
    threshold_seconds: Optional[float] = None
    measured_seconds: Optional[float] = None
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
        return TITLE_TEMPLATES[self.primary_rule].format(zone=self.zone_name)


@dataclass(frozen=True)
class IncidentChange:
    """Something the pipeline must persist."""

    kind: str  #"opened", "updated" or "closed"
    draft: IncidentDraft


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
            draft = self._new_draft(zone, event, event.event_id, "restricted_entry")
            draft.event_ids.append(event.event_id)
            changes.append(IncidentChange("opened", draft))
        elif event.event_type == EventType.ZONE_DWELL_THRESHOLD_EXCEEDED:
            entry_id = event.attributes["entry_event_id"]
            threshold = event.attributes.get("threshold_seconds")
            draft = self._drafts.get((zone.zone_id, event.track_id, entry_id))
            if draft is None:
                draft = self._new_draft(zone, event, entry_id, "prolonged_presence", start=None)
                draft.event_ids.extend([entry_id, event.event_id])
                draft.threshold_seconds = threshold
                draft.measured_seconds = event.attributes.get("dwell_seconds")
                self._reprioritize(draft)
                changes.append(IncidentChange("opened", draft))
            else:  #Upgrade restricted_entry to prolonged_presence (same incident)
                if "prolonged_presence" not in draft.rule_ids:
                    draft.rule_ids.append("prolonged_presence")
                draft.event_ids.append(event.event_id)
                draft.threshold_seconds = threshold
                draft.measured_seconds = event.attributes.get("dwell_seconds")
                self._reprioritize(draft)
                changes.append(IncidentChange("updated", draft))
        elif event.event_type == EventType.ZONE_EXIT:
            draft = self._drafts.pop((zone.zone_id, event.track_id, event.attributes["entry_event_id"]), None)
            if draft is not None:
                draft.event_ids.append(event.event_id)
                draft.end_seconds = event.timestamp
                if draft.threshold_seconds is not None:
                    draft.measured_seconds = event.attributes.get("dwell_seconds")
                    self._reprioritize(draft)
                draft.status = "pending_analysis"
                changes.append(IncidentChange("closed", draft))
        return changes

    # --- internals
    def _new_draft(self, zone: ZoneSpec, event: EngineEvent, entry_event_id: str, rule_id: str,
                   start: Optional[float] = -1.0) -> IncidentDraft:
        start_seconds = event.timestamp if start == -1.0 else self._entry_time(event)
        draft = IncidentDraft(
            key=(rule_id, zone.zone_id, event.track_id, entry_event_id), zone_id=zone.zone_id,
            zone_name=zone.name, track_id=event.track_id, entry_event_id=entry_event_id,
            start_seconds=start_seconds, rule_ids=[rule_id],
        )
        self._reprioritize(draft)
        self._drafts[(zone.zone_id, event.track_id, entry_event_id)] = draft
        return draft

    @staticmethod
    def _entry_time(event: EngineEvent) -> float:
        """Start of the stay: the dwell event minus its dwell time."""
        return round(event.timestamp - float(event.attributes.get("dwell_seconds", 0.0)), 3)

    @staticmethod
    def _reprioritize(draft: IncidentDraft) -> None:
        priority, policy = priority_for(
            draft.primary_rule, measured=draft.measured_seconds, threshold=draft.threshold_seconds
        )
        draft.review_priority, draft.policy_id = priority, policy
