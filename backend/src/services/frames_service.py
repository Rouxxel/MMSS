"""
#############################################################################
### Frames service
###
### @file frames_service.py
### @author Sebastian Russo
### @date 2026
#############################################################################

Serves stored redacted frames of a run and builds redacted preview frames for the
zone editor. A preview is decoded on demand, redacted with a fresh redactor and
encoded; the raw frame never leaves this function.
"""

#Native imports
from typing import Optional

#Third-party imports
import cv2
import numpy as np
from sqlalchemy import select
from sqlalchemy.orm import Session as DbSession

#Other files imports
from src.redaction import factory as redaction_factory
from src.redaction.redactor import load_stored_frame
from src.redaction.types import PixelBox
from src.resources.db.models import DetectionRecord, FrameRecord, VideoRecord
from src.resources.storage import files, frame_store
from src.utils.secure_file_io import read_bytes
from src.services.runs_service import require_run
from src.services.sessions_service import require_session
from src.services.video_service import require_video_ready
from src.utils.problem_details import MmssError
from src.video.source import Frame


def get_run_frame(db: DbSession, run_id: str, frame_number: int) -> bytes:
    """Bytes of a stored (redacted) sampled frame."""
    run = require_run(db, run_id)
    known = db.execute(
        select(FrameRecord.frame_number).where(FrameRecord.run_id == run_id, FrameRecord.frame_number == frame_number)
    ).first()
    data = frame_store.read_frame(run.session_id, run_id, frame_number) if known else None
    if data is None:
        raise MmssError("not-found", 404, "That frame was not sampled in this run.")
    return data


def get_annotated_frame(db: DbSession, run_id: str, frame_number: int, track_id: Optional[int]) -> bytes:
    """
    The stored redacted frame with the zone and the box of ``track_id`` drawn on a copy.

    Built from the stored (already redacted) image and cached under evidence/.
    """
    run = require_run(db, run_id)
    data = get_run_frame(db, run_id, frame_number)
    path = frame_store.evidence_path(run.session_id, run_id, frame_number, track_id or 0)
    if path.is_file():
        return read_bytes(path)
    image = cv2.imdecode(np.frombuffer(data, np.uint8), cv2.IMREAD_COLOR)
    if image is None:
        raise MmssError("not-found", 404, "That frame could not be read.")
    timestamp = db.execute(select(FrameRecord.video_timestamp_seconds).where(
        FrameRecord.run_id == run_id, FrameRecord.frame_number == frame_number)).scalar_one()
    video = db.execute(select(VideoRecord).where(VideoRecord.session_id == run.session_id)).scalar_one()
    scale = image.shape[1] / float(video.width)  #Stored frames may be narrower than the source
    box = None
    if track_id is not None:
        row = db.execute(select(DetectionRecord).where(
            DetectionRecord.run_id == run_id, DetectionRecord.frame_number == frame_number,
            DetectionRecord.track_id == track_id)).scalars().first()
        if row is not None:
            box = PixelBox(row.x1 * scale, row.y1 * scale, row.x2 * scale, row.y2 * scale)
    zones = run.config.get("zones") or []
    polygon = [tuple(p) for p in zones[0]["polygon"]] if zones else None
    frame_store.write_evidence(
        run.session_id, run_id, load_stored_frame(image, frame_number, timestamp), track_id or 0, box, polygon,
    )
    return read_bytes(path)


def preview_frame(db: DbSession, session_id: str, seconds: float) -> bytes:
    """Redacted JPEG of the frame nearest to ``seconds``."""
    require_session(db, session_id)
    video = db.execute(select(VideoRecord).where(VideoRecord.session_id == session_id)).scalar_one_or_none()
    if video is None:
        raise MmssError("not-found", 404, "This session has no video yet.")
    require_video_ready(video.status)  #A preparing or failed video has no redacted file to preview
    if not redaction_factory.face_model_available():
        raise MmssError("redaction-unavailable", 503, "The face model is not available, so no preview can be shown.")
    seconds = min(max(seconds, 0.0), max(video.duration_seconds - 0.001, 0.0))
    cap = cv2.VideoCapture(str(files.video_path(session_id)))
    try:
        cap.set(cv2.CAP_PROP_POS_MSEC, seconds * 1000.0)
        ok, image = cap.read()
    finally:
        cap.release()
    if not ok or image is None:
        raise MmssError("video-invalid", 422, "The requested frame could not be decoded.")
    try:
        redactor = redaction_factory.build_redactor()
        result = redactor.apply(Frame(0, round(seconds, 3), image))
        del image  #The raw frame is not used again
        return frame_store.encode_jpeg(result.frame)
    except MmssError:
        raise
    except Exception as exc:  # pylint: disable=broad-exception-caught
        raise MmssError("redaction-unavailable", 503, "Redaction failed, so no preview can be shown.") from exc
