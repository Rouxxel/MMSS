"""
#############################################################################
### Video service
###
### @file video_service.py
### @author Sebastian Russo
### @date 2026
#############################################################################

Upload validation and storage, plus HTTP Range streaming helpers. Content is
validated by decoding it, not by extension alone. Paths come from server IDs only.
"""

#Native imports
import os
import shutil
from pathlib import Path
from typing import BinaryIO, Iterator, Optional

#Third-party imports
from sqlalchemy import select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session as DbSession

#Other files imports
from src.core_specs.configuration.settings import get_settings
from src.jobs import queue
from src.models.enums import JobType, VideoStatus
from src.models.video import Video
from src.resources.db.models import VideoRecord, ZoneRecord
from src.resources.storage import files
from src.services.mappers import to_video
from src.services.sessions_service import require_session
from src.utils.custom_logger import log_handler
from src.utils.ids import new_id
from src.utils.problem_details import MmssError
from src.video.probe import ProbeError, probe_video

ALLOWED_EXTENSION = ".mp4"
ALLOWED_CONTENT_TYPE = "video/mp4"


def _safe_display_name(name: Optional[str]) -> str:
    """Original filename kept as metadata only. Never used in a path."""
    base = (name or "video.mp4").replace("\\", "/").split("/")[-1]
    return base[:255] or "video.mp4"


def check_declared_size(content_length: Optional[int]) -> None:
    """Reject early when the declared request size already exceeds the cap."""
    limit = get_settings().max_upload_mb * 1024 * 1024
    if content_length is not None and content_length > limit + 1024 * 1024:  #Allow multipart overhead
        raise MmssError("video-too-large", 413, f"The upload exceeds {get_settings().max_upload_mb} MB.")


def upload_video(
    db: DbSession, session_id: str, filename: Optional[str], content_type: Optional[str], source: BinaryIO,
) -> Video:
    """Validate, store and register the video of a session."""
    settings = get_settings()
    session = require_session(db, session_id)
    if db.execute(select(VideoRecord.video_id).where(VideoRecord.session_id == session_id)).first():
        raise MmssError("video-already-uploaded", 409, "This session already has a video.")
    display_name = _safe_display_name(filename)
    if Path(display_name).suffix.lower() != ALLOWED_EXTENSION or (content_type or "").lower() != ALLOWED_CONTENT_TYPE:
        raise MmssError("video-unsupported-type", 415, "Only .mp4 files with the video/mp4 type are accepted.")

    original = files.original_upload_path(session_id)
    try:
        size = files.stream_to_file(original, source, settings.max_upload_mb * 1024 * 1024)
    except files.UploadTooLarge as exc:
        raise MmssError("video-too-large", 413, f"The upload exceeds {settings.max_upload_mb} MB.") from exc

    try:
        probe = probe_video(original)
    except ProbeError as exc:
        original.unlink(missing_ok=True)
        raise MmssError("video-invalid", 422, str(exc)) from exc
    if probe.duration_seconds > settings.max_video_seconds:
        original.unlink(missing_ok=True)
        raise MmssError(
            "video-too-long", 422,
            f"The video is {probe.duration_seconds:.0f} s long; the limit is {settings.max_video_seconds} s.",
        )

    rec = VideoRecord(
        video_id=new_id("vid"), session_id=session_id, original_filename=display_name,
        content_type=ALLOWED_CONTENT_TYPE, size_bytes=size, duration_seconds=probe.duration_seconds,
        frame_count=probe.frame_count, fps=probe.fps, width=probe.width, height=probe.height,
        codec=probe.codec, timestamp_source=probe.timestamp_source,
        status=VideoStatus.PREPARING.value, preparation_error=None,
    )
    db.add(rec)
    queue.enqueue(db, JobType.PREPARE_VIDEO.value, session_id=session_id)
    has_zone = db.execute(select(ZoneRecord.zone_id).where(ZoneRecord.session_id == session_id)).first()
    session.status = "ready" if has_zone else "video_uploaded"
    try:
        _provisional_copy(original, files.video_path(session_id))
        db.commit()
    except IntegrityError as exc:  #Two uploads raced; the unique constraint decides
        db.rollback()
        raise MmssError("video-already-uploaded", 409, "This session already has a video.") from exc
    except BaseException:
        db.rollback()
        files.discard_upload(session_id)
        raise
    db.refresh(rec)
    log_handler.info(f"Video stored session_id={session_id} size_bytes={size} duration={probe.duration_seconds}"
                     " status=preparing")
    return to_video(rec)


def _provisional_copy(original: Path, dest: Path) -> None:
    """
    Make the upload readable at ``files.video_path`` until the prepare_video job replaces it.

    Transitional until readiness gating (M2-05): runs and streaming still read
    ``files.video_path`` while the video is ``preparing``. A hard link costs no space;
    the redacted transcode later replaces this path atomically, and every failure path
    deletes it together with the original.
    """
    dest.unlink(missing_ok=True)
    try:
        os.link(original, dest)
    except OSError:
        shutil.copyfile(original, dest)



def stored_video_path(db: DbSession, session_id: str) -> Path:
    """Path of the session's video, or not-found."""
    require_session(db, session_id)
    if not db.execute(select(VideoRecord.video_id).where(VideoRecord.session_id == session_id)).first():
        raise MmssError("not-found", 404, "This session has no video yet.")
    path = files.video_path(session_id)
    if not path.is_file():
        raise MmssError("not-found", 404, "The video file is missing.")
    return path


"""RANGE HELPERS-----------------------------------------------------------"""
def parse_range(header: str, size: int) -> Optional[tuple[int, int]]:
    """Parse a single ``bytes=start-end`` range. None when unsatisfiable or unsupported."""
    units, _, spec = header.partition("=")
    if units.strip().lower() != "bytes" or "," in spec:
        return None
    start_s, _, end_s = spec.strip().partition("-")
    try:
        if start_s == "":
            if not end_s:
                return None
            start, end = max(size - int(end_s), 0), size - 1
        else:
            start, end = int(start_s), (int(end_s) if end_s else size - 1)
    except ValueError:
        return None
    end = min(end, size - 1)
    return (start, end) if 0 <= start <= end < size else None


def iter_file(path: Path, start: int, end: int, chunk: int = 1024 * 1024) -> Iterator[bytes]:
    """Yield bytes ``start..end`` inclusive in chunks."""
    with open(path, "rb") as handle:
        handle.seek(start)
        remaining = end - start + 1
        while remaining > 0:
            data = handle.read(min(chunk, remaining))
            if not data:
                break
            remaining -= len(data)
            yield data
