"""
#############################################################################
### Sources service
###
### @file sources_service.py
### @author Sebastian Russo
### @date 2026
#############################################################################

Camera sources: create (with the authorization confirmation), list, read, delete and test.
The URL is stored encrypted and responses carry only the masked form (INV-20). MMSS never
searches for cameras and never probes any host except the stored URL of a source the operator
added. The test endpoint opens the stream, reads one frame, redacts it, returns it as a base64
JPEG and closes the stream; the raw frame never leaves this function.
"""

#Native imports
import base64
import time
from datetime import datetime, timezone
from pathlib import Path
from typing import Callable, Optional

#Third-party imports
from sqlalchemy import select
from sqlalchemy.orm import Session as DbSession

#Other files imports
from src.models.enums import SourceStatus
from src.models.source import Source, SourceAuthorization, SourceCreate, SourceList, SourceTestResponse
from src.redaction import factory as redaction_factory
from src.redaction.types import RedactedFrame
from src.resources.db.models import AnalysisRunRecord, LiveFrameRecord, SessionRecord, SourceRecord
from src.resources.storage import frame_store
from src.sources.secrets import decrypt_url, encrypt_url, host_of, mask_url, validate_scheme
from src.utils.custom_logger import log_handler
from src.utils.ids import new_id
from src.utils.problem_details import MmssError
from src.video.live import Capture, open_cv_capture
from src.video.source import Frame

TEST_TIMEOUT_SECONDS = 10.0


def to_source(rec: SourceRecord, db: Optional[DbSession] = None) -> Source:
    """ORM row to API model. The status and frame age come from the source's active live run, if any."""
    status, age = SourceStatus.OFFLINE, None
    if db is not None:
        live = db.execute(
            select(LiveFrameRecord).join(AnalysisRunRecord, AnalysisRunRecord.run_id == LiveFrameRecord.run_id)
            .join(SessionRecord, SessionRecord.session_id == AnalysisRunRecord.session_id)
            .where(SessionRecord.source_id == rec.source_id, AnalysisRunRecord.mode == "live",
                   AnalysisRunRecord.status.in_(["queued", "processing"]))
        ).scalars().first()
        if live is not None:
            status, age = SourceStatus(live.source_status), live.last_frame_age_seconds
    return Source(
        source_id=rec.source_id, name=rec.name, kind=rec.kind, url_masked=rec.url_masked,
        has_credentials=rec.has_credentials,
        authorization=SourceAuthorization(confirmed=True, confirmed_by=rec.authorization_confirmed_by,
                                          confirmed_at=rec.authorization_confirmed_at),
        status=status, last_frame_age_seconds=age, created_at=rec.created_at,
    )


def require_source(db: DbSession, source_id: str) -> SourceRecord:
    """Load a source or raise not-found."""
    rec = db.get(SourceRecord, source_id)
    if rec is None:
        raise MmssError("not-found", 404, "Source not found.")
    return rec


def create_source(db: DbSession, body: SourceCreate) -> Source:
    """Store a source. Needs the authorization confirmation (validated by the model: 422 without)."""
    url = body.url.get_secret_value().strip()
    validate_scheme(body.kind.value, url)
    masked, has_credentials = mask_url(url)
    rec = SourceRecord(
        source_id=new_id("src"), name=body.name, kind=body.kind.value, url_encrypted=encrypt_url(url),
        url_masked=masked, has_credentials=has_credentials,
        authorization_confirmed_by=body.authorization.confirmed_by,
        authorization_confirmed_at=datetime.now(timezone.utc),
    )
    db.add(rec)
    db.commit()
    db.refresh(rec)
    log_handler.info(f"Source created source_id={rec.source_id} host={host_of(url)}")  #Host only, never the URL
    return to_source(rec, db)


def list_sources(db: DbSession) -> SourceList:
    """All sources, newest first."""
    rows = db.execute(select(SourceRecord).order_by(SourceRecord.source_id.desc())).scalars()
    return SourceList(items=[to_source(r, db) for r in rows])


def delete_source(db: DbSession, source_id: str) -> None:
    """Delete a source that no session uses."""
    rec = require_source(db, source_id)
    if db.execute(select(SessionRecord.session_id).where(SessionRecord.source_id == source_id)).first():
        raise MmssError("source-in-use", 409, "A session uses this source. Delete the session first.")
    db.delete(rec)
    db.commit()


def read_one_frame(url: str, kind: str, timeout: float = TEST_TIMEOUT_SECONDS,
                   factory: Callable[[str], Capture] = open_cv_capture) -> Optional[Frame]:
    """Open the stream, read one frame, close the stream. Returns None when no frame arrives in time."""
    cap = factory(url if kind != "file_loop" else str(Path(url)))
    try:
        deadline = time.monotonic() + timeout
        while time.monotonic() < deadline and cap.isOpened():
            if cap.grab():
                ok, image = cap.retrieve()
                if ok and image is not None:
                    return Frame(0, 0.0, image)
            else:
                break
        return None
    finally:
        cap.release()


def test_source(db: DbSession, source_id: str, factory: Callable[[str], Capture] = open_cv_capture,
                redactor=None) -> SourceTestResponse:
    """Connect to the stored URL and return one redacted preview. Failures never include the URL."""
    rec = require_source(db, source_id)
    if redactor is None:
        if not redaction_factory.face_model_available():
            raise MmssError("redaction-unavailable", 503, "The face model is not available, so no preview is possible.")
        redactor = redaction_factory.build_redactor()
    try:
        raw = read_one_frame(decrypt_url(rec.url_encrypted), rec.kind, factory=factory)
    except MmssError:
        raise
    except Exception as exc:  # pylint: disable=broad-exception-caught
        log_handler.warning(f"Source test failed source_id={source_id} error={type(exc).__name__}")
        raw = None
    if raw is None:
        raise MmssError("source-unreachable", 502, "The source did not deliver a frame. Check the address and network.")
    try:
        redactor.reset()
        redacted: RedactedFrame = redactor.apply(raw).frame  #Fail closed: an error means no preview
    except Exception as exc:  # pylint: disable=broad-exception-caught
        log_handler.error(f"Preview dropped source_id={source_id} error={type(exc).__name__}")
        raise MmssError("redaction-unavailable", 503, "The preview could not be redacted, so it was not returned.") from exc
    finally:
        del raw
    jpeg = frame_store.encode_jpeg(redacted)
    return SourceTestResponse(status=SourceStatus.ONLINE, preview_jpeg_base64=base64.b64encode(jpeg).decode("ascii"))
