"""
#############################################################################
### Context builders
###
### @file builders.py
### @author Sebastian Russo
### @date 2026
#############################################################################

Reads the database and builds the typed, structured context of each agent. Contexts hold
values only (no bytes, no file paths). Times are formatted here, once, by `format_time`.
"""

#Native imports
from dataclasses import dataclass
from typing import Optional

#Third-party imports
from shapely.geometry import Point
from sqlalchemy import select
from sqlalchemy.orm import Session as DbSession

from src.agents.contexts import BehaviorContext, InvestigatorContext, RiskContext, VisionContext, build_allowed
from src.investigation.views import EventView, FrameSample, RuleView, format_time
from src.perception.association import candidate_key
from src.redaction.types import PixelBox
from src.resources.db.models import (
    AnalysisRunRecord, DetectionRecord, EventRecord, FrameRecord, IncidentRecord, SessionRecord,
)
from src.zones.geometry import anchor_point, build_polygon


@dataclass
class IncidentData:
    """Everything read from the database for one incident."""

    incident: IncidentRecord
    run: AnalysisRunRecord
    session: SessionRecord
    rules: list[RuleView]
    events: list[EventView]
    track_events: list[EventView]
    samples: list[FrameSample]
    available_frames: list[int]
    zone_names: dict[str, str]


def event_view(rec: EventRecord, zone_names: dict[str, str]) -> EventView:
    """EventRecord to a pre-formatted view."""
    return EventView(
        event_id=rec.event_id, event_type=rec.event_type, timestamp=rec.video_timestamp_seconds,
        display_time=format_time(rec.video_timestamp_seconds), frame_number=rec.frame_number,
        track_id=rec.track_id, zone_id=rec.zone_id, zone_name=zone_names.get(rec.zone_id or ""),
        confidence=rec.confidence, attributes=dict(rec.attributes or {}), object_type=rec.object_type,
        class_name=rec.class_name,
    )


def candidate_rows(db: DbSession, incident: IncidentRecord, frame_numbers: list[int], width: int,
                   height: int) -> dict[int, DetectionRecord]:
    """Per frame, the most confident detection that belongs to the candidate incident's subject."""
    rule = incident.rules_triggered[0]
    rows = db.execute(select(DetectionRecord).where(
        DetectionRecord.run_id == incident.run_id, DetectionRecord.object_group == rule.get("object_group"),
        DetectionRecord.class_name == rule.get("class_name"), DetectionRecord.frame_number.in_(frame_numbers)
    ).order_by(DetectionRecord.confidence.desc())).scalars().all()
    out: dict[int, DetectionRecord] = {}
    for row in rows:
        key = candidate_key(row.object_group, row.class_name, row.track_id, PixelBox(row.x1, row.y1, row.x2, row.y2),
                            width, height)
        if key == incident.subject_key:
            out.setdefault(row.frame_number, row)
    return out


def frame_size(db: DbSession, run: AnalysisRunRecord) -> tuple[int, int]:
    """Source frame size: the video row for file runs, the size recorded at start for live runs."""
    from src.resources.db.models import VideoRecord  # pylint: disable=import-outside-toplevel
    video = db.execute(select(VideoRecord).where(VideoRecord.session_id == run.session_id)).scalar_one_or_none()
    if video is not None:
        return video.width, video.height
    if run.frame_width and run.frame_height:
        return run.frame_width, run.frame_height
    raise ValueError("the size of the source frames is unknown")


def load_incident_data(db: DbSession, incident_id: str) -> IncidentData:
    """Load incident, run, session, events and the frame samples of the stay."""
    incident = db.get(IncidentRecord, incident_id)
    run = db.get(AnalysisRunRecord, incident.run_id)
    session = db.get(SessionRecord, incident.session_id)
    zones = run.config.get("zones") or []
    zone_names = {z["zone_id"]: z["name"] for z in zones}
    rules = [RuleView(
        rule_id=r["rule_id"], zone_name=r.get("zone_name"), threshold_seconds=r.get("threshold_seconds"),
        measured_seconds=r.get("measured_seconds"), object_group=r.get("object_group"),
        class_name=r.get("class_name"), peak_confidence=r.get("peak_confidence"),
        confirmations=r.get("confirmations"),
    ) for r in incident.rules_triggered]
    rows = db.execute(select(EventRecord).where(EventRecord.event_id.in_(incident.event_ids))
                      .order_by(EventRecord.sequence)).scalars().all()
    events = [event_view(r, zone_names) for r in rows]
    track_rows = db.execute(
        select(EventRecord).where(EventRecord.run_id == incident.run_id, EventRecord.track_id == incident.track_id,
                                  EventRecord.event_type.in_(["track_started", "track_ended"]))
        .order_by(EventRecord.sequence)
    ).scalars().all()
    track_events = [event_view(r, zone_names) for r in track_rows]

    start, end = incident.start_seconds, incident.end_seconds if incident.end_seconds is not None else float("inf")
    frame_rows = db.execute(
        select(FrameRecord.frame_number, FrameRecord.video_timestamp_seconds)
        .where(FrameRecord.run_id == incident.run_id, FrameRecord.video_timestamp_seconds >= start,
               FrameRecord.video_timestamp_seconds <= end)
        .order_by(FrameRecord.frame_number)
    ).all()
    width, height = frame_size(db, run)
    frame_numbers = [f for f, _ in frame_rows] or [-1]
    candidate = bool(rules) and rules[0].rule_id in ("weapon_candidate", "fire_or_smoke", "hazard_label",
                                                      "animal_presence")
    if candidate:  #Detections of the same group and class whose key matches the incident's subject
        detections = candidate_rows(db, incident, frame_numbers, width, height)
    else:
        detections = {d.frame_number: d for d in db.execute(
            select(DetectionRecord).where(DetectionRecord.run_id == incident.run_id,
                                          DetectionRecord.track_id == incident.track_id,
                                          DetectionRecord.frame_number.in_(frame_numbers))
        ).scalars()}
    polygon = None
    zone = next((z for z in zones if z["zone_id"] == incident.zone_id), None)
    if zone is not None:
        polygon = build_polygon([tuple(p) for p in zone["polygon"]])
    samples = []
    for number, ts in frame_rows:
        det = detections.get(number)
        distance = None
        if det is not None and polygon is not None:
            anchor = anchor_point(det.x1, det.y1, det.x2, det.y2, width, height)
            distance = round(polygon.exterior.distance(Point(anchor)), 4)
        samples.append(FrameSample(frame_number=number, timestamp=ts, observed=det is not None,
                                   confidence=det.confidence if det else None, boundary_distance=distance,
                                   box_height=round(det.y2 - det.y1, 1) if det else None))
    return IncidentData(incident, run, session, rules, events, track_events, samples,
                        [f for f, _ in frame_rows], zone_names)


def _base(data: IncidentData, extra_events: Optional[list[EventView]] = None) -> dict:
    events = data.events
    all_events = events + (extra_events or [])
    return dict(
        incident_id=data.incident.incident_id, run_id=data.incident.run_id, track_id=data.incident.track_id,
        session_name=data.session.name, camera_id=data.session.camera_id, rules=data.rules, events=events,
        allowed=build_allowed(all_events, data.rules, frame_numbers=data.available_frames),
    )


def vision_context(data: IncidentData) -> VisionContext:
    """Samples of the stay plus the run's failed-frame count."""
    return VisionContext(samples=data.samples, frames_failed=data.run.frames_failed, **_base(data))


def behavior_context(data: IncidentData, quality: str, uncertainties: list[str]) -> BehaviorContext:
    """Ordered events plus the vision quality notes."""
    return BehaviorContext(evidence_quality=quality, vision_uncertainties=uncertainties, **_base(data))


def risk_context(data: IncidentData, quality: str, behavior_text: Optional[str], behavior_failed: bool,
                 vision_failed: bool, vision_next_step: Optional[str],
                 verdict: str = "unavailable") -> RiskContext:
    """Rule data plus the earlier findings' outcome."""
    return RiskContext(evidence_quality=quality, behavior_summary=behavior_text, behavior_failed=behavior_failed,
                       vision_failed=vision_failed, recommended_by_vision=vision_next_step, verdict=verdict, **_base(data))


def investigator_context(data: IncidentData, uncertainties: list[str], gap_flagged: bool, priority: Optional[str],
                         policy_id: Optional[str], basis: Optional[str], behavior_text: Optional[str]
                         ) -> InvestigatorContext:
    """Everything the Investigator needs."""
    return InvestigatorContext(
        title=data.incident.title, location=data.session.location, track_events=data.track_events,
        samples=data.samples, available_frames=data.available_frames, uncertainties=uncertainties,
        gap_flagged=gap_flagged, priority=priority, policy_id=policy_id, priority_basis=basis,
        behavior_summary=behavior_text, **_base(data, data.track_events),
    )
