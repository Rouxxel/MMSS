"""
#############################################################################
### Run analysis (file mode)
###
### @file run_analysis.py
### @author Sebastian Russo
### @date 2026
#############################################################################

Walks the sampled frames of a run. Per frame, in this order:
1. check cancel;
2. the `general` detector reads the raw frame in memory (boxes only);
3. the redactor pixelates faces and plates (fail closed: any failure drops the frame,
   including its detections, and is counted);
4. the redacted frame is stored; other adapters run on the redacted frame;
5. detections are merged, tracked, stored; the event engine and incident rules run.
Raw frames exist only as a local variable of one loop iteration.
"""

#Native imports
from collections import deque
from dataclasses import dataclass, field, replace
from datetime import datetime, timedelta, timezone
from typing import Callable, Optional, Protocol

#Third-party imports
from sqlalchemy import insert, select, update
from sqlalchemy.dialects.postgresql import insert as pg_insert
from sqlalchemy.orm import Session as DbSession

#Other files imports
from src.events.engine import CandidateObs, EngineConfig, EngineEvent, EventEngine, TrackObs, ZoneSpec
from src.incidents.rules import (
    CANDIDATE_GROUPS, CandidateIncidentRules, IncidentChange, IncidentDraft, ZoneIncidentRules,
)
from src.perception.association import attach_host, candidate_key, overlapping_person
from src.jobs import queue
from src.models.enums import ObjectGroup
from src.models.registry import MOVING_GROUPS, WEAPON_LIKE_GROUPS
from src.models.run import RunConfig
from src.orchestration.run_state import finalize_run_if_done
from src.perception.bank import DetectorBank
from src.perception.types import Detection, Tracker
from src.redaction.types import PixelBox, RedactedFrame, RedactionResult
from src.resources.db.models import (
    AnalysisRunRecord, DetectionRecord, EventRecord, FrameRecord, IncidentRecord, SessionRecord, TrackRecord,
    VideoRecord,
)
from src.resources.storage import files, frame_store
from src.utils.custom_logger import log_handler
from src.utils.ids import new_id
from src.video.source import FileVideoSource, Frame, VideoSource, expected_sampled_frames, sampling_step
from src.zones.geometry import anchor_point, build_polygon

PROGRESS_EVERY = 10


@dataclass
class LiveHooks:
    """Live-mode behavior of the pipeline. No frame is stored continuously: redacted frames are kept in
    memory (pre-roll) and written as evidence only while an incident is open."""

    preroll_frames: int
    wall_start: datetime
    #Called with the redacted frame, its detections and the sampled frame number after each processed frame
    frame_hook: Optional[Callable[[RedactedFrame, list[Detection], int], None]] = None
FAIL_RATIO_LIMIT = 0.05
MIN_FRAMES_FOR_RATIO = 20


class RedactorLike(Protocol):
    """What the pipeline needs from a redactor."""

    def reset(self) -> None:
        """Start a new run."""

    def set_vehicle_boxes(self, boxes: list[PixelBox]) -> None:
        """Vehicle boxes of the next frame."""

    def apply(self, raw: Frame) -> RedactionResult:
        """Redact one frame."""


def _now() -> datetime:
    return datetime.now(timezone.utc)


def build_file_source(db: DbSession, run: AnalysisRunRecord) -> VideoSource:
    """Open the session's stored video as a VideoSource."""
    video = db.execute(select(VideoRecord).where(VideoRecord.session_id == run.session_id)).scalar_one()
    return FileVideoSource(
        files.video_path(run.session_id), video.fps, video.width, video.height, video.frame_count,
        video.timestamp_source,
    )


def zone_specs(config: RunConfig) -> list[ZoneSpec]:
    """Zones of the run snapshot as engine specs."""
    return [
        ZoneSpec(
            zone_id=z.zone_id, name=z.name, polygon=build_polygon(z.polygon),
            groups=frozenset(g.value for g in z.rules.groups),
            dwell_threshold_seconds=z.rules.dwell_threshold_seconds, alert_on_entry=z.rules.alert_on_entry,
        )
        for z in config.zones
    ]


@dataclass
class _TrackStats:
    group: str
    class_name: str
    first: float
    last: float
    observed: int = 0
    conf_sum: float = 0.0
    conf_min: float = 1.0


@dataclass
class _Totals:
    processed: int = 0
    failed: int = 0
    redacted: int = 0
    dropped: int = 0
    faces: int = 0
    plates: int = 0
    detections: int = 0
    events: int = 0
    incidents: int = 0
    last_ts: Optional[float] = None
    tracks: dict[int, _TrackStats] = field(default_factory=dict)


LIFECYCLE_GROUPS = frozenset({ObjectGroup.PERSON, ObjectGroup.ANIMAL, ObjectGroup.VEHICLE})


def associate(tracked: list[Detection], untracked: list[Detection]) -> tuple[list[Detection], list[Detection]]:
    """
    Position facts only: attach a hazard label to the host it sits on (at least 60% inside), and note
    which person track a weapon-like candidate overlaps. Nothing is inferred about a person.
    """
    hosts = [(d, d.box, d.confidence) for d in untracked if d.object_group == ObjectGroup.HAZARD_HOST]
    persons = [(d.track_id, d.box) for d in tracked if d.object_group == ObjectGroup.PERSON]

    def enrich(det: Detection) -> Detection:
        if det.object_group == ObjectGroup.HAZARD_LABEL:
            host = attach_host(det.box, hosts)
            if host is not None:
                return replace(det, attached_to={
                    "class_name": host.class_name, "confidence": host.confidence,
                    "bounding_box": {"x1": host.box.x1, "y1": host.box.y1, "x2": host.box.x2, "y2": host.box.y2},
                })
        elif det.object_group in WEAPON_LIKE_GROUPS:
            return replace(det, overlaps_track_id=overlapping_person(det.box, persons))
        return det

    return [enrich(d) for d in tracked], [enrich(d) for d in untracked]


def candidate_observations(dets: list[Detection], width: int, height: int) -> list[CandidateObs]:
    """Candidate observations for this frame, keyed so the same object keeps the same key."""
    out = []
    for det in dets:
        if det.object_group.value not in CANDIDATE_GROUPS:
            continue
        key = candidate_key(det.object_group.value, det.class_name, det.track_id, det.box, width, height)
        out.append(CandidateObs(
            key=key, object_group=det.object_group.value, class_name=det.class_name, confidence=det.confidence,
            track_id=det.track_id, detector=det.source_detector, attached_to=det.attached_to,
            overlaps_track_id=det.overlaps_track_id,
        ))
    return out


class _Persistor:
    """Writes detections, events and incidents of one run."""

    def __init__(self, db: DbSession, run_id: str, session_id: str, camera_id: str,
                 wall_start: Optional[datetime] = None):
        self.db, self.run_id, self.session_id, self.camera_id = db, run_id, session_id, camera_id
        self.wall_start = wall_start
        self.incident_ids: dict[int, str] = {}  #id(draft) -> incident_id

    def detections(self, frame_number: int, ts: float, dets: list[Detection]) -> None:
        if not dets:
            return
        self.db.execute(insert(DetectionRecord), [{
            "detection_id": new_id("det"), "run_id": self.run_id, "frame_number": frame_number,
            "video_timestamp_seconds": ts, "object_group": d.object_group.value, "class_name": d.class_name,
            "confidence": d.confidence, "x1": d.box.x1, "y1": d.box.y1, "x2": d.box.x2, "y2": d.box.y2,
            "track_id": d.track_id, "source_detector": d.source_detector, "attached_to": d.attached_to,
            "overlaps_track_id": d.overlaps_track_id,
        } for d in dets])

    def events(self, events: list[EngineEvent]) -> None:
        if not events:
            return
        self.db.execute(insert(EventRecord), [{
            "event_id": e.event_id, "run_id": self.run_id, "session_id": self.session_id,
            "camera_id": self.camera_id, "captured_at": (self.wall_start + timedelta(seconds=e.timestamp)
                                                          if self.wall_start else None), "sequence": e.sequence, "event_type": e.event_type.value,
            "video_timestamp_seconds": e.timestamp, "frame_number": e.frame_number, "track_id": e.track_id,
            "object_type": e.object_group, "class_name": e.class_name, "zone_id": e.zone_id,
            "confidence": e.confidence, "attributes": e.attributes,
            "evidence_frames": [{"run_id": self.run_id, "frame_number": e.frame_number}],
        } for e in events])

    @staticmethod
    def _rules_json(draft: IncidentDraft) -> list[dict]:
        return [{
            "rule_id": rule, "zone_id": draft.zone_id, "zone_name": draft.zone_name,
            "threshold_seconds": draft.threshold_seconds if rule == "prolonged_presence" else None,
            "measured_seconds": draft.measured_seconds if rule == "prolonged_presence" else None,
            "object_group": draft.object_group, "class_name": draft.class_name,
            "peak_confidence": draft.peak_confidence, "confirmations": draft.confirmations,
        } for rule in draft.rule_ids]

    def incident(self, change: IncidentChange) -> None:
        draft = change.draft
        values = {
            "title": draft.title, "rule_id": draft.primary_rule, "rules_triggered": self._rules_json(draft),
            "end_seconds": draft.end_seconds, "status": draft.status, "review_priority": draft.review_priority,
            "event_ids": list(draft.event_ids),
        }
        if change.kind == "opened":
            incident_id = new_id("inc")
            self.incident_ids[id(draft)] = incident_id
            self.db.execute(insert(IncidentRecord).values(
                incident_id=incident_id, run_id=self.run_id, session_id=self.session_id, camera_id=self.camera_id,
                subject_key=draft.subject_key, start_event_id=draft.start_event_id,
                track_id=draft.track_id, zone_id=draft.zone_id, start_seconds=draft.start_seconds,
                priority_provisional=True, uncertainties=[], evidence_frames=[], **values,
            ))
        else:
            self.db.execute(
                update(IncidentRecord).where(IncidentRecord.incident_id == self.incident_ids[id(draft)])
                .values(**values)
            )

    def tracks(self, stats: dict[int, _TrackStats], sampling_fps: float) -> None:
        if not stats:
            return
        self.db.execute(insert(TrackRecord), [{
            "run_id": self.run_id, "track_id": tid, "object_group": s.group, "class_name": s.class_name,
            "first_seen_seconds": s.first, "last_seen_seconds": s.last, "observed_frames": s.observed,
            "expected_frames": max(s.observed, round((s.last - s.first) * sampling_fps) + 1),
            "mean_confidence": round(s.conf_sum / s.observed, 4), "min_confidence": s.conf_min,
        } for tid, s in sorted(stats.items())])


def run_analysis(  # pylint: disable=too-many-locals,too-many-statements,too-many-branches
    session_factory: Callable[[], DbSession], run_id: str, job_id: str, redactor: RedactorLike,
    bank: DetectorBank, tracker_factory: Callable[[RunConfig], Tracker],
    source_factory: Optional[Callable[[DbSession, AnalysisRunRecord], VideoSource]] = None,
    live: Optional[LiveHooks] = None,
) -> str:
    """
    Process one run. Returns the final run status.

    The job row carries the cancel flag; the run row carries progress and the final status.
    """
    with session_factory() as db:
        run = db.get(AnalysisRunRecord, run_id)
        if run is None:
            raise ValueError("run not found")
        config = RunConfig.model_validate(run.config)
        source = (source_factory or build_file_source)(db, run)
        step = sampling_step(source.fps, config.sampling_fps)
        run.status = "processing"
        run.started_at = _now()
        run.frames_total = None if live else expected_sampled_frames(source.frame_count, step)
        session_id = run.session_id
        camera_id = db.get(SessionRecord, session_id).camera_id
        db.commit()

    redactor.reset()
    tracker = tracker_factory(config)
    engine = EventEngine(zone_specs(config), EngineConfig(
        config.entry_confirm_frames, config.exit_confirm_frames, config.track_lost_timeout_seconds,
        config.confirm_k, config.confirm_m, config.clear_after_seconds))
    zone_rules = ZoneIncidentRules(zone_specs(config))
    candidate_rules = CandidateIncidentRules()
    totals = _Totals()
    status, error = "completed", None
    min_conf = min([config.confidence_threshold, *config.thresholds.values()])

    with session_factory() as db:
        out = _Persistor(db, run_id, session_id, camera_id, live.wall_start if live else None)
        preroll: deque = deque(maxlen=live.preroll_frames if live else 1)
        open_incidents = 0

        def handle(released: list[EngineEvent]) -> None:
            nonlocal open_incidents
            out.events(released)
            totals.events += len(released)
            for event in released:
                for change in zone_rules.process(event) + candidate_rules.process(event):
                    out.incident(change)
                    totals.incidents += 1 if change.kind == "opened" else 0
                    if change.kind == "opened" and live:  #Write the in-memory pre-roll (already redacted) as evidence
                        open_incidents += 1
                        for old in preroll:
                            frame_store.save_frame(session_id, run_id, old)
                    if change.kind == "closed" and live:
                        open_incidents = max(0, open_incidents - 1)
                    if change.kind == "opened":  #Verification and the alert start as soon as the incident opens
                        queue.enqueue(db, "verify_incident", run_id=run_id, incident_id=out.incident_ids[id(change.draft)])
                    if change.kind == "closed":  #The stay ended: queue the agent workflow for this incident
                        queue.enqueue(db, "investigate_incident", run_id=run_id, incident_id=out.incident_ids[id(change.draft)])

        def flush() -> None:
            db.execute(update(AnalysisRunRecord).where(AnalysisRunRecord.run_id == run_id).values(
                frames_processed=totals.processed, frames_failed=totals.failed,
                current_video_timestamp=totals.last_ts, frames_redacted=totals.redacted,
                frames_dropped=totals.dropped, faces_blurred=totals.faces, plates_blurred=totals.plates,
                detections_count=totals.detections, events_count=totals.events,
                incidents_count=totals.incidents,
            ))
            db.commit()

        sample_index = -1
        for raw in source.frames(config.sampling_fps):
            sample_index += 1
            if queue.is_cancel_requested(db, job_id):
                status = "cancelled"
                break
            totals.processed += 1
            totals.last_ts = raw.timestamp_seconds
            try:
                if raw.image is None:
                    raise ValueError("frame could not be decoded")
                general = bank.detect_raw(raw.image, sample_index, raw.frame_number, min_conf)  #Boxes only
                redactor.set_vehicle_boxes([d.box for d in general if d.object_group == ObjectGroup.VEHICLE])
                result = redactor.apply(raw)  #Fail closed: any error drops the frame
                if live is None:
                    frame_store.save_frame(session_id, run_id, result.frame)
                else:  #Live: keep redacted frames in memory; store them only while an incident is open
                    preroll.append(result.frame)
                    if open_incidents > 0:
                        frame_store.save_frame(session_id, run_id, result.frame)
                person_boxes = [d.box for d in general if d.object_group == ObjectGroup.PERSON]
                others = bank.detect_redacted(result.frame.image, sample_index, raw.frame_number, min_conf, person_boxes)
                merged = bank.merge(general + others, config.confidence_threshold, config.thresholds)
                tracked = tracker.update([d for d in merged if d.object_group in MOVING_GROUPS], raw.frame_number)
                tracked_boxes = {(d.box, d.class_name) for d in tracked}
                untracked = [d for d in merged if (d.box, d.class_name) not in tracked_boxes]
                tracked, untracked = associate(tracked, untracked)
                observations = []
                for det in tracked:
                    if det.object_group in LIFECYCLE_GROUPS:  #Weapon-like objects get candidate events, not tracks
                        observations.append(TrackObs(
                            det.track_id, det.object_group.value, det.class_name, det.confidence,
                            anchor_point(det.box.x1, det.box.y1, det.box.x2, det.box.y2, source.width, source.height),
                        ))
                candidates = candidate_observations(tracked + untracked, source.width, source.height)
                with db.begin_nested():  #A savepoint: a failure here drops only this frame's rows
                    db.execute(pg_insert(FrameRecord).values(
                        run_id=run_id, frame_number=raw.frame_number,
                        video_timestamp_seconds=raw.timestamp_seconds,
                    ).on_conflict_do_nothing())
                    out.detections(raw.frame_number, raw.timestamp_seconds, tracked + untracked)
                    handle(engine.process_frame(raw.frame_number, raw.timestamp_seconds, observations, candidates,
                                          bank.groups_run(sample_index)))
                totals.detections += len(tracked) + len(untracked)
                for det in tracked:
                    stats = totals.tracks.setdefault(det.track_id, _TrackStats(
                        det.object_group.value, det.class_name, raw.timestamp_seconds, raw.timestamp_seconds))
                    stats.last, stats.observed = raw.timestamp_seconds, stats.observed + 1
                    stats.conf_sum += det.confidence
                    stats.conf_min = min(stats.conf_min, det.confidence)
                totals.redacted += 1
                if live and live.frame_hook:
                    live.frame_hook(result.frame, tracked + untracked, raw.frame_number)
                totals.faces += result.faces
                totals.plates += result.plates
            except Exception as exc:  # pylint: disable=broad-exception-caught
                totals.failed += 1
                totals.dropped += 1
                log_handler.error(
                    f"Frame dropped run_id={run_id} frame={raw.frame_number} error={type(exc).__name__}"
                )
            finally:
                del raw  #Do not keep the raw frame beyond this iteration
            if totals.processed % PROGRESS_EVERY == 0:
                flush()
            if totals.processed >= MIN_FRAMES_FOR_RATIO and totals.failed / totals.processed > FAIL_RATIO_LIMIT:
                status, error = "failed", "More than 5% of sampled frames could not be processed."
                break
        else:
            if totals.processed and totals.failed / totals.processed > FAIL_RATIO_LIMIT:
                status, error = "failed", "More than 5% of sampled frames could not be processed."
        handle(engine.finish())  #Close open stays and incidents (video_end semantics)
        out.tracks(totals.tracks, config.sampling_fps)
        flush()
        db.execute(update(AnalysisRunRecord).where(AnalysisRunRecord.run_id == run_id)
                   .values(status=status, error=error, finished_at=_now()))
        db.commit()
        if status == "completed":  #Incidents still waiting for analysis keep the run in "investigating"
            db.execute(update(AnalysisRunRecord).where(AnalysisRunRecord.run_id == run_id)
                       .values(status="investigating", finished_at=None))
            db.commit()
            finalize_run_if_done(db, run_id)
    log_handler.info(f"Run finished run_id={run_id} status={status} processed={totals.processed} "
                     f"failed={totals.failed} events={totals.events} incidents={totals.incidents}")
    return status
