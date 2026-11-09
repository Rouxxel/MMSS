"""
#############################################################################
### Run analysis (file mode)
###
### @file run_analysis.py
### @author Sebastian Russo
### @date 2026
#############################################################################

Walks the sampled frames of a run. For every frame: check cancel, redact (fail
closed: a failure drops the frame and is counted), store the redacted JPEG and
update progress. Detection, tracking and events join this loop in Phase 3 and later.
Raw frames exist only as a local variable of one loop iteration.
"""

#Native imports
from datetime import datetime, timezone
from typing import Callable, Optional, Protocol

#Third-party imports
from sqlalchemy import select
from sqlalchemy.dialects.postgresql import insert as pg_insert
from sqlalchemy.orm import Session as DbSession

#Other files imports
from src.jobs import queue
from src.redaction.types import RedactionResult
from src.resources.db.models import AnalysisRunRecord, FrameRecord, VideoRecord
from src.resources.storage import files, frame_store
from src.utils.custom_logger import log_handler
from src.video.source import FileVideoSource, Frame, VideoSource, expected_sampled_frames, sampling_step

PROGRESS_EVERY = 10
FAIL_RATIO_LIMIT = 0.05
MIN_FRAMES_FOR_RATIO = 20


class RedactorLike(Protocol):
    """What the pipeline needs from a redactor."""

    def reset(self) -> None:
        """Start a new run."""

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


def run_analysis(  # pylint: disable=too-many-locals,too-many-statements
    session_factory: Callable[[], DbSession], run_id: str, job_id: str, redactor: RedactorLike,
    source_factory: Optional[Callable[[DbSession, AnalysisRunRecord], VideoSource]] = None,
) -> str:
    """
    Process one run. Returns the final run status.

    The job row carries the cancel flag. The run row carries progress and the
    final status.
    """
    with session_factory() as db:
        run = db.get(AnalysisRunRecord, run_id)
        if run is None:
            raise ValueError("run not found")
        sampling_fps = float(run.config["sampling_fps"])
        source = (source_factory or build_file_source)(db, run)
        step = sampling_step(source.fps, sampling_fps)
        run.status = "processing"
        run.started_at = _now()
        run.frames_total = expected_sampled_frames(source.frame_count, step)
        db.commit()
        session_id = run.session_id

    redactor.reset()
    processed = failed = redacted = dropped = faces = plates = 0
    last_ts: Optional[float] = None
    status, error = "completed", None

    with session_factory() as db:
        def flush() -> None:
            db.execute(
                AnalysisRunRecord.__table__.update().where(AnalysisRunRecord.run_id == run_id).values(
                    frames_processed=processed, frames_failed=failed, current_video_timestamp=last_ts,
                    frames_redacted=redacted, frames_dropped=dropped, faces_blurred=faces, plates_blurred=plates,
                )
            )
            db.commit()

        for raw in source.frames(sampling_fps):
            if queue.is_cancel_requested(db, job_id):
                status = "cancelled"
                break
            processed += 1
            last_ts = raw.timestamp_seconds
            try:
                if raw.image is None:
                    raise ValueError("frame could not be decoded")
                result = redactor.apply(raw)  #Fail closed: any error drops the frame
                frame_store.save_frame(session_id, run_id, result.frame)
                db.execute(pg_insert(FrameRecord).values(
                    run_id=run_id, frame_number=raw.frame_number,
                    video_timestamp_seconds=raw.timestamp_seconds,
                ).on_conflict_do_nothing())
                redacted += 1
                faces += result.faces
                plates += result.plates
            except Exception as exc:  # pylint: disable=broad-exception-caught
                failed += 1
                dropped += 1
                log_handler.error(
                    f"Frame dropped run_id={run_id} frame={raw.frame_number} error={type(exc).__name__}"
                )
            finally:
                del raw  #Do not keep the raw frame beyond this iteration
            if processed % PROGRESS_EVERY == 0:
                flush()
            if processed >= MIN_FRAMES_FOR_RATIO and failed / processed > FAIL_RATIO_LIMIT:
                status, error = "failed", "More than 5% of sampled frames could not be processed."
                break
        else:
            if processed and failed / processed > FAIL_RATIO_LIMIT:
                status, error = "failed", "More than 5% of sampled frames could not be processed."
        flush()
        db.execute(
            AnalysisRunRecord.__table__.update().where(AnalysisRunRecord.run_id == run_id)
            .values(status=status, error=error, finished_at=_now())
        )
        db.commit()
    log_handler.info(f"Run finished run_id={run_id} status={status} processed={processed} failed={failed}")
    return status
