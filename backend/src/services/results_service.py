"""
#############################################################################
### Results service
###
### @file results_service.py
### @author Sebastian Russo
### @date 2026
#############################################################################

Read side for detections, events and incidents. Detections come in time windows (frames
without detections are included, so the client knows the frame was analyzed). Events are
read incrementally by sequence. Short explanations of incidents come from fixed templates.
"""

#Native imports
import base64
from typing import Optional

#Third-party imports
from sqlalchemy import case, func, select
from sqlalchemy.orm import Session as DbSession

#Other files imports
from src.core_specs.configuration.settings import mmss_config
from src.models.common import BoundingBox, VideoSize
from src.models.detection import AttachedTo, DetectionFrame, DetectionItem, DetectionsResponse
from src.models.enums import EventType, ObjectGroup
from src.models.event import Event, EventList
from src.models.incident import (
    Incident, IncidentDetail, IncidentList, IncidentSummary, RuleTriggered,
)
from src.models.finding import AgentFinding
from src.resources.db.models import (
    AgentFindingRecord, ReportRecord, VerificationRecord, AnalysisRunRecord, DetectionRecord, EventRecord, FrameRecord, IncidentRecord, SessionRecord, VideoRecord,
)
from src.models.verification import Verification
from src.services import alerts_service, reviews_service
from src.services.runs_service import require_run, to_run
from src.services.sessions_service import require_session
from src.utils.problem_details import MmssError


def resolve_run(db: DbSession, session_id: str, run_id: Optional[str]) -> AnalysisRunRecord:
    """The given run, or the latest run of the session."""
    session = require_session(db, session_id)
    rid = run_id or session.latest_run_id
    if rid is None:
        raise MmssError("not-found", 404, "This session has no runs yet.")
    run = require_run(db, rid)
    if run.session_id != session_id:
        raise MmssError("not-found", 404, "Run not found.")
    return run


"""DETECTIONS-----------------------------------------------------------"""
def list_detections(
    db: DbSession, session_id: str, run_id: Optional[str], start: float, end: float,
) -> DetectionsResponse:
    """Detections of all analyzed frames with start <= timestamp <= end."""
    run = resolve_run(db, session_id, run_id)
    video = db.execute(select(VideoRecord).where(VideoRecord.session_id == session_id)).scalar_one()
    frames = db.execute(
        select(FrameRecord.frame_number, FrameRecord.video_timestamp_seconds)
        .where(FrameRecord.run_id == run.run_id, FrameRecord.video_timestamp_seconds >= start,
               FrameRecord.video_timestamp_seconds <= end)
        .order_by(FrameRecord.frame_number)
    ).all()
    by_frame: dict[int, list[DetectionItem]] = {number: [] for number, _ in frames}
    if by_frame:
        rows = db.execute(
            select(DetectionRecord).where(DetectionRecord.run_id == run.run_id,
                                          DetectionRecord.frame_number.in_(list(by_frame)))
            .order_by(DetectionRecord.frame_number, DetectionRecord.detection_id)
        ).scalars()
        for row in rows:
            by_frame[row.frame_number].append(DetectionItem(
                object_group=ObjectGroup(row.object_group), class_name=row.class_name,
                confidence=row.confidence,
                bounding_box=BoundingBox(x1=row.x1, y1=row.y1, x2=row.x2, y2=row.y2),
                track_id=row.track_id, source_detector=row.source_detector,
                overlaps_track_id=row.overlaps_track_id,
                attached_to=AttachedTo.model_validate(row.attached_to) if row.attached_to else None,
            ))
    return DetectionsResponse(
        run_id=run.run_id, sampling_fps=float(run.config["sampling_fps"]),
        video=VideoSize(width=video.width, height=video.height),
        frames=[DetectionFrame(frame_number=n, video_timestamp_seconds=ts, detections=by_frame[n])
                for n, ts in frames],
    )


"""EVENTS-----------------------------------------------------------"""
def to_event(rec: EventRecord) -> Event:
    """ORM row to API model."""
    return Event(
        event_id=rec.event_id, run_id=rec.run_id, session_id=rec.session_id, camera_id=rec.camera_id,
        sequence=rec.sequence, event_type=EventType(rec.event_type),
        video_timestamp_seconds=rec.video_timestamp_seconds,
        captured_at=rec.captured_at, frame_number=rec.frame_number, track_id=rec.track_id,
        object_type=ObjectGroup(rec.object_type), class_name=rec.class_name, zone_id=rec.zone_id,
        confidence=rec.confidence, attributes=rec.attributes, evidence_frames=rec.evidence_frames,
    )


def list_events(
    db: DbSession, session_id: str, run_id: Optional[str], after_sequence: int, limit: int,
    event_type: Optional[EventType], object_group: Optional[ObjectGroup], track_id: Optional[int],
    zone_id: Optional[str],
) -> EventList:
    """Events with sequence > after_sequence, ordered by sequence."""
    run = resolve_run(db, session_id, run_id)
    stmt = select(EventRecord).where(EventRecord.run_id == run.run_id, EventRecord.sequence > after_sequence)
    if event_type is not None:
        stmt = stmt.where(EventRecord.event_type == event_type.value)
    if object_group is not None:
        stmt = stmt.where(EventRecord.object_type == object_group.value)
    if track_id is not None:
        stmt = stmt.where(EventRecord.track_id == track_id)
    if zone_id is not None:
        stmt = stmt.where(EventRecord.zone_id == zone_id)
    items = [to_event(r) for r in db.execute(stmt.order_by(EventRecord.sequence).limit(limit)).scalars()]
    last = max((e.sequence for e in items), default=after_sequence)
    return EventList(items=items, last_sequence=last, run_status=to_run(run).status)


"""INCIDENTS-----------------------------------------------------------"""
def to_incident(rec: IncidentRecord) -> Incident:
    """ORM row to API model."""
    return Incident(
        incident_id=rec.incident_id, run_id=rec.run_id, session_id=rec.session_id, camera_id=rec.camera_id,
        title=rec.title, rules_triggered=[RuleTriggered.model_validate(r) for r in rec.rules_triggered],
        track_id=rec.track_id, zone_id=rec.zone_id, start_seconds=rec.start_seconds, end_seconds=rec.end_seconds,
        status=rec.status, review_priority=rec.review_priority, priority_provisional=rec.priority_provisional,
        event_ids=rec.event_ids, summary=rec.summary, summary_provenance=rec.summary_provenance,
        uncertainties=rec.uncertainties, evidence_frames=rec.evidence_frames,
        verification_id=rec.verification_id, alert_id=rec.alert_id,
        created_at=rec.created_at, updated_at=rec.updated_at,
    )


def short_explanation(rec: IncidentRecord) -> str:
    """First sentence of the summary, or a fixed template built from the rule data."""
    if rec.summary:
        return rec.summary.split(". ")[0].rstrip(".") + "."
    rule = next((r for r in rec.rules_triggered if r["rule_id"] == "prolonged_presence"), rec.rules_triggered[0])
    zone = rule.get("zone_name") or "the configured zone"
    if rule["rule_id"] == "prolonged_presence" and rule.get("measured_seconds") is not None:
        return (f"Anonymous track #{rec.track_id} remained in {zone} for {rule['measured_seconds']:.0f} s "
                f"(configured threshold {rule['threshold_seconds']:.0f} s).")
    return f"Anonymous track #{rec.track_id} entered {zone}."


def _summary(rec: IncidentRecord, session_name: str) -> IncidentSummary:
    return IncidentSummary(
        incident_id=rec.incident_id, session_id=rec.session_id, session_name=session_name,
        camera_id=rec.camera_id, title=rec.title, review_priority=rec.review_priority, status=rec.status,
        start_seconds=rec.start_seconds, end_seconds=rec.end_seconds, short_explanation=short_explanation(rec),
        created_at=rec.created_at,
    )


def _decode_offset(cursor: Optional[str]) -> int:
    if not cursor:
        return 0
    try:
        return max(0, int(base64.urlsafe_b64decode(cursor.encode()).decode()))
    except Exception as exc:  # pylint: disable=broad-exception-caught
        raise MmssError("validation", 422, "Invalid cursor.") from exc


def list_incidents(db: DbSession, status: Optional[str], priority: Optional[str], session_id: Optional[str],
                   limit: int, cursor: Optional[str]) -> IncidentList:
    """Incident Center order: needs-review statuses first, then priority (high first), then newest."""
    status_rank = case(
        (IncidentRecord.status.in_(["awaiting_human_review", "analysis_incomplete"]), 0), else_=1)
    priority_rank = case((IncidentRecord.review_priority == "high", 0),
                         (IncidentRecord.review_priority == "medium", 1), else_=2)
    stmt = select(IncidentRecord, SessionRecord.name).join(
        SessionRecord, SessionRecord.session_id == IncidentRecord.session_id)
    if status:
        stmt = stmt.where(IncidentRecord.status == status)
    if priority:
        stmt = stmt.where(IncidentRecord.review_priority == priority)
    if session_id:
        stmt = stmt.where(IncidentRecord.session_id == session_id)
    offset = _decode_offset(cursor)
    rows = db.execute(
        stmt.order_by(status_rank, priority_rank, IncidentRecord.created_at.desc(), IncidentRecord.incident_id.desc())
        .offset(offset).limit(limit + 1)
    ).all()
    page = rows[:limit]
    next_cursor = base64.urlsafe_b64encode(str(offset + limit).encode()).decode() if len(rows) > limit else None
    return IncidentList(items=[_summary(rec, name) for rec, name in page], next_cursor=next_cursor)


def list_session_incidents(db: DbSession, session_id: str, run_id: Optional[str]) -> IncidentList:
    """Incidents of one run, ordered by start time."""
    run = resolve_run(db, session_id, run_id)
    name = require_session(db, session_id).name
    rows = db.execute(
        select(IncidentRecord).where(IncidentRecord.run_id == run.run_id)
        .order_by(IncidentRecord.start_seconds, IncidentRecord.incident_id)
    ).scalars()
    return IncidentList(items=[_summary(r, name) for r in rows])


def to_verification(rec: VerificationRecord) -> Verification:
    """ORM row to API model."""
    return Verification(
        verification_id=rec.verification_id, incident_id=rec.incident_id, method=rec.method, model=rec.model,
        verdict=rec.verdict, confidence=rec.confidence, object_description=rec.object_description,
        visible_evidence=rec.visible_evidence, alternative_explanations=rec.alternative_explanations,
        evidence_frames=rec.evidence_frames, generation=rec.generation, created_at=rec.created_at,
    )


def verifications_for(db: DbSession, incident_id: str) -> list[Verification]:
    """Verifications of an incident, oldest first."""
    return [to_verification(r) for r in db.execute(
        select(VerificationRecord).where(VerificationRecord.incident_id == incident_id)
        .order_by(VerificationRecord.created_at)).scalars()]


def get_incident(db: DbSession, incident_id: str) -> IncidentDetail:
    """Incident with its events. Findings, verifications, alerts and reviews arrive in later phases."""
    rec = db.get(IncidentRecord, incident_id)
    if rec is None:
        raise MmssError("not-found", 404, "Incident not found.")
    events = []
    if rec.event_ids:
        events = [to_event(e) for e in db.execute(
            select(EventRecord).where(EventRecord.event_id.in_(rec.event_ids)).order_by(EventRecord.sequence)
        ).scalars()]
    findings = [AgentFinding.model_validate(r.body) for r in db.execute(
        select(AgentFindingRecord).where(AgentFindingRecord.incident_id == incident_id)
        .order_by(AgentFindingRecord.step)).scalars()]
    has_report = db.execute(select(ReportRecord.report_id).where(ReportRecord.incident_id == incident_id)).first()
    return IncidentDetail(
        incident=to_incident(rec), events=events, findings=findings, verifications=verifications_for(db, incident_id),
        alerts=alerts_service.for_incident(db, incident_id),
        reviews=reviews_service.list_reviews(db, incident_id), report_available=has_report is not None,
    )


def count_events(db: DbSession) -> int:
    """Total events across runs (for the Overview stats)."""
    return db.execute(select(func.count()).select_from(EventRecord)).scalar_one()


def window_limit() -> int:
    """Maximum window length of the detections endpoint."""
    return mmss_config["limits"]["detections_window_seconds"]
