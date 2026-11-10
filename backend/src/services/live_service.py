"""
#############################################################################
### Live service
###
### @file live_service.py
### @author Sebastian Russo
### @date 2026
#############################################################################

API side of live runs (start, stop, status, latest frame) and the worker-side `LiveViewWriter`
that publishes the latest REDACTED frame and the source health into the `live_frames` row (one
row per run, overwritten, deleted when the run ends). Raw frames never reach this module:
the writer takes a `RedactedFrame` only. Live endpoints are gated by `auth.gate.require_live`.
"""

#Native imports
import time
from datetime import datetime, timezone
from typing import Optional

#Third-party imports
from sqlalchemy import func, select
from sqlalchemy.dialects.postgresql import insert as pg_insert
from sqlalchemy.orm import Session as DbSession

#Other files imports
from src.core_specs.configuration.settings import get_settings
from src.jobs import queue
from src.models.enums import SourceStatus
from src.models.run import AnalysisRun
from src.models.system import LiveCounts, LiveSourceHealth, LiveStatus
from src.perception.types import Detection
from src.redaction import factory as redaction_factory
from src.redaction.types import PixelBox, RedactedFrame, require_redacted
from src.resources.db.models import (
    AlertRecord, AnalysisRunRecord, EventRecord, IncidentRecord, LiveFrameRecord, SourceRecord,
)
from src.resources.storage import frame_store
from src.services import runs_service
from src.services.sessions_service import require_session
from src.utils.custom_logger import log_handler
from src.utils.ids import new_id
from src.utils.problem_details import MmssError

ACTIVE = ("queued", "processing")


def _active_live_run(db: DbSession, session_id: Optional[str] = None) -> Optional[AnalysisRunRecord]:
    stmt = select(AnalysisRunRecord).where(AnalysisRunRecord.mode == "live", AnalysisRunRecord.status.in_(ACTIVE))
    if session_id is not None:
        stmt = stmt.where(AnalysisRunRecord.session_id == session_id)
    return db.execute(stmt.order_by(AnalysisRunRecord.run_id.desc())).scalars().first()


def start_live(db: DbSession, session_id: str) -> AnalysisRun:
    """Create a live run and queue its job."""
    session = require_session(db, session_id)
    if session.source_type != "live" or not session.source_id:
        raise MmssError("session-not-ready", 409, "This session is not a live session with a camera source.")
    if db.get(SourceRecord, session.source_id) is None:
        raise MmssError("session-not-ready", 409, "The camera source of this session no longer exists.")
    if _active_live_run(db, session_id) is not None:
        raise MmssError("live-active", 409, "A live run is already active for this session.")
    active = db.execute(select(func.count()).select_from(AnalysisRunRecord).where(
        AnalysisRunRecord.mode == "live", AnalysisRunRecord.status.in_(ACTIVE))).scalar_one()
    if active >= get_settings().max_live_sources:
        raise MmssError("live-active", 409, "The maximum number of live runs is already active.")
    if not redaction_factory.face_model_available():
        raise MmssError("redaction-unavailable", 503, "The face model is not available, so no run can start.")
    settings = get_settings()
    config = runs_service.build_config(db, session_id, None, settings.default_sampling_fps)
    rec = AnalysisRunRecord(run_id=new_id("run"), session_id=session_id, mode="live", status="queued",
                            config=config.model_dump(mode="json"))
    db.add(rec)
    db.flush()
    queue.enqueue(db, "live_run", run_id=rec.run_id)
    session.latest_run_id, session.status = rec.run_id, "processing"
    db.commit()
    db.refresh(rec)
    log_handler.info(f"Live run queued run_id={rec.run_id} session_id={session_id}")
    return runs_service.to_run(rec)


def stop_live(db: DbSession, session_id: str) -> AnalysisRun:
    """Ask the active live run to stop. Open incidents are closed and investigated by the worker."""
    require_session(db, session_id)
    run = _active_live_run(db, session_id)
    if run is None:
        raise MmssError("live-not-active", 409, "No live run is active for this session.")
    return runs_service.cancel_run(db, run.run_id)


def _latest_row(db: DbSession, session_id: str) -> tuple[AnalysisRunRecord, Optional[LiveFrameRecord]]:
    require_session(db, session_id)
    run = _active_live_run(db, session_id)
    if run is None:
        raise MmssError("live-not-active", 409, "No live run is active for this session.")
    return run, db.get(LiveFrameRecord, run.run_id)


def get_frame(db: DbSession, session_id: str, annotate: bool) -> tuple[bytes, LiveFrameRecord]:
    """The latest redacted JPEG (annotated or plain) and its metadata."""
    _, row = _latest_row(db, session_id)
    data = None if row is None else (row.jpeg_annotated if annotate else row.jpeg) or row.jpeg
    if row is None or data is None:
        raise MmssError("not-found", 404, "No live frame is available yet.")
    return data, row


def get_status(db: DbSession, session_id: str) -> LiveStatus:
    """Source health, rate, drops and counters of the active live run."""
    run, row = _latest_row(db, session_id)
    session = require_session(db, session_id)
    started = run.started_at or run.created_at
    elapsed = max(0.0, (datetime.now(timezone.utc) - started).total_seconds())
    last_sequence = db.execute(select(func.coalesce(func.max(EventRecord.sequence), 0)).where(
        EventRecord.run_id == run.run_id)).scalar_one()
    active_alerts = db.execute(select(func.count()).select_from(AlertRecord).join(
        IncidentRecord, IncidentRecord.incident_id == AlertRecord.incident_id).where(
        IncidentRecord.run_id == run.run_id, AlertRecord.status == "active")).scalar_one()
    stats = runs_service._stats(run)  # pylint: disable=protected-access
    return LiveStatus(
        run_id=run.run_id,
        source=LiveSourceHealth(
            source_id=session.source_id, status=SourceStatus(row.source_status if row else "connecting"),
            last_frame_age_seconds=row.last_frame_age_seconds if row else None),
        elapsed_seconds=elapsed, fps=row.fps if row else 0.0, dropped_frames=row.dropped_frames if row else 0,
        redaction=stats,
        counts=LiveCounts(detections=run.detections_count, events=run.events_count, incidents=run.incidents_count,
                          active_alerts=active_alerts),
        last_sequence=last_sequence,
    )


class LiveViewWriter:
    """Worker side: publishes the latest redacted frame and the source health (at most once per interval)."""

    def __init__(self, session_factory, run_id: str, zone_polygons: list[list[tuple[float, float]]], reader,
                 min_interval: float = 0.4):
        self._factory, self._run_id, self._zones, self._reader = session_factory, run_id, zone_polygons, reader
        self._min_interval, self._last_write = min_interval, 0.0
        self._started = time.monotonic()
        self._processed = 0
        self.dropped = 0

    def frame(self, frame: RedactedFrame, detections: list[Detection], frame_number: int, captured_at) -> None:
        """Publish one processed frame. Failures are logged and never stop the run."""
        redacted = require_redacted(frame)  #INV-17: only redacted pixels are cached
        self._processed += 1
        now = time.monotonic()
        if now - self._last_write < self._min_interval:
            return
        self._last_write = now
        try:
            boxes = [(PixelBox(d.box.x1, d.box.y1, d.box.x2, d.box.y2),
                      f"{d.class_name}{'' if d.track_id is None else f' #{d.track_id}'} {d.confidence:.2f}")
                     for d in detections]
            plain = frame_store.encode_jpeg(redacted)
            annotated = frame_store.encode_live_view(redacted, boxes, self._zones)
            self._upsert(jpeg=plain, jpeg_annotated=annotated, frame_number=frame_number,
                         video_timestamp_seconds=redacted.timestamp_seconds, captured_at=captured_at)
        except Exception as exc:  # pylint: disable=broad-exception-caught
            log_handler.warning(f"Live view update failed run_id={self._run_id} error={type(exc).__name__}")

    def health(self) -> None:
        """Publish source health only (used while no frames arrive)."""
        now = time.monotonic()
        if now - self._last_write < self._min_interval:
            return
        self._last_write = now
        try:
            self._upsert()
        except Exception as exc:  # pylint: disable=broad-exception-caught
            log_handler.warning(f"Live health update failed run_id={self._run_id} error={type(exc).__name__}")

    def _upsert(self, **frame_fields) -> None:
        elapsed = max(time.monotonic() - self._started, 0.001)
        values = {"run_id": self._run_id, "source_status": self._reader.health(),
                  "last_frame_age_seconds": self._reader.frame_age(), "fps": round(self._processed / elapsed, 2),
                  "dropped_frames": self.dropped, **frame_fields}
        with self._factory() as db:
            stmt = pg_insert(LiveFrameRecord).values(
                **{"frame_number": 0, "video_timestamp_seconds": 0.0, **values})
            update = {k: v for k, v in values.items() if k != "run_id"}
            db.execute(stmt.on_conflict_do_update(index_elements=["run_id"], set_=update))
            db.commit()

    def clear(self) -> None:
        """Remove the cached frame when the run ends."""
        with self._factory() as db:
            row = db.get(LiveFrameRecord, self._run_id)
            if row is not None:
                db.delete(row)
                db.commit()
