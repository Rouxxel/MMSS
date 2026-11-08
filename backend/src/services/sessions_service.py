"""
#############################################################################
### Sessions service
###
### @file sessions_service.py
### @author Sebastian Russo
### @date 2026
#############################################################################

Create, list (keyset pagination), read and delete simulation sessions. Deleting a
session removes its rows (cascade) and its directory under DATA_DIR.
"""

#Native imports
import base64
from typing import Optional

#Third-party imports
from sqlalchemy import select
from sqlalchemy.orm import Session as DbSession

#Other files imports
from src.core_specs.configuration.settings import get_settings
from src.models.enums import SessionSourceType
from src.models.session import Session, SessionCreate, SessionDetail, SessionList, SessionSummary
from src.resources.db.models import SessionRecord, VideoRecord, ZoneRecord
from src.resources.storage import files
from src.services.mappers import to_video, to_zone
from src.utils.custom_logger import log_handler
from src.utils.ids import new_id
from src.utils.problem_details import MmssError


def to_session(rec: SessionRecord) -> Session:
    """ORM row to API model."""
    return Session(
        session_id=rec.session_id, name=rec.name, camera_id=rec.camera_id, location=rec.location,
        simulated_start_time=rec.simulated_start_time, status=rec.status,
        source_type=rec.source_type, source_id=rec.source_id, latest_run_id=rec.latest_run_id,
        created_at=rec.created_at, updated_at=rec.updated_at,
    )


def require_session(db: DbSession, session_id: str) -> SessionRecord:
    """Load a session or raise not-found."""
    rec = db.get(SessionRecord, session_id)
    if rec is None:
        raise MmssError("not-found", 404, "Session not found.")
    return rec


def create_session(db: DbSession, body: SessionCreate) -> Session:
    """Create a session. Live sessions need live mode enabled and a source (Phase 6)."""
    if body.source_type == SessionSourceType.LIVE:
        if not get_settings().live_ready:
            raise MmssError("live-disabled", 409, "Live mode is not enabled on this server.")
        if body.source_id is None:
            raise MmssError("validation", 422, "A live session needs a source_id.")
    rec = SessionRecord(
        session_id=new_id("ses"), name=body.name, camera_id=body.camera_id, location=body.location,
        simulated_start_time=body.simulated_start_time, status="created",
        source_type=body.source_type.value, source_id=body.source_id,
    )
    db.add(rec)
    db.commit()
    db.refresh(rec)
    log_handler.info(f"Session created session_id={rec.session_id}")
    return to_session(rec)


def _encode_cursor(session_id: str) -> str:
    return base64.urlsafe_b64encode(session_id.encode()).decode()


def _decode_cursor(cursor: str) -> str:
    try:
        value = base64.urlsafe_b64decode(cursor.encode()).decode()
    except Exception as exc:  # pylint: disable=broad-exception-caught
        raise MmssError("validation", 422, "Invalid cursor.") from exc
    return value


def list_sessions(db: DbSession, status: Optional[str], limit: int, cursor: Optional[str]) -> SessionList:
    """Newest first. Cursor is the last session_id of the previous page."""
    stmt = select(SessionRecord).order_by(SessionRecord.session_id.desc()).limit(limit + 1)
    if status:
        stmt = stmt.where(SessionRecord.status == status)
    if cursor:
        stmt = stmt.where(SessionRecord.session_id < _decode_cursor(cursor))
    rows = list(db.execute(stmt).scalars())
    page, more = rows[:limit], len(rows) > limit
    items = [
        SessionSummary(**to_session(r).model_dump(), incident_count=0, awaiting_review_count=0)
        for r in page
    ]
    return SessionList(items=items, next_cursor=_encode_cursor(page[-1].session_id) if more and page else None)


def get_detail(db: DbSession, session_id: str) -> SessionDetail:
    """Session with its video, zones and latest run (runs arrive in Phase 2)."""
    rec = require_session(db, session_id)
    video = db.execute(select(VideoRecord).where(VideoRecord.session_id == session_id)).scalar_one_or_none()
    zones = db.execute(
        select(ZoneRecord).where(ZoneRecord.session_id == session_id).order_by(ZoneRecord.position)
    ).scalars()
    return SessionDetail(
        session=to_session(rec), video=to_video(video) if video else None,
        zones=[to_zone(z) for z in zones], latest_run=None,
    )


def delete_session(db: DbSession, session_id: str) -> None:
    """Delete rows (cascade) and then files. File failures are reported as internal errors."""
    rec = require_session(db, session_id)
    db.delete(rec)
    db.commit()
    try:
        files.delete_session_files(session_id)
    except OSError as exc:
        log_handler.error(f"Session files could not be removed session_id={session_id} error={type(exc).__name__}")
        raise MmssError("internal", 500, "Session data was removed but its files could not be deleted.") from exc
    log_handler.info(f"Session deleted session_id={session_id}")
