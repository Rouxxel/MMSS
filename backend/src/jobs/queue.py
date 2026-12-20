"""
#############################################################################
### Job queue
###
### @file queue.py
### @author Sebastian Russo
### @date 2026
#############################################################################

Postgres-backed job queue: enqueue, claim with FOR UPDATE SKIP LOCKED, heartbeat,
finish, cancel and the stale-job sweep. Every function takes a session; the caller
decides how it is created, so tests can use the rollback fixture.
"""

#Native imports
from datetime import datetime, timedelta, timezone
from typing import Optional, Sequence

#Third-party imports
from sqlalchemy import select, update
from sqlalchemy.orm import Session as DbSession

#Other files imports
from src.orchestration.run_state import finalize_run_if_done
from src.resources.db.models import AnalysisRunRecord, IncidentRecord, JobRecord, VideoRecord
from src.resources.storage import files
from src.utils.ids import new_id

STALE_AFTER_SECONDS = 60
INCIDENT_JOB_TYPES = ("verify_incident", "investigate_incident")
PREPARE_VIDEO_JOB = "prepare_video"
STALE_PREPARATION_LABEL = "stale"
HEARTBEAT_SECONDS = 5


def _now() -> datetime:
    return datetime.now(timezone.utc)


def enqueue(db: DbSession, job_type: str, run_id: Optional[str] = None,
            incident_id: Optional[str] = None, session_id: Optional[str] = None) -> JobRecord:
    """Add a queued job. The caller commits. ``session_id`` is for session-scoped jobs (prepare_video)."""
    job = JobRecord(job_id=new_id("job"), type=job_type, status="queued", run_id=run_id, incident_id=incident_id,
                    session_id=session_id)
    db.add(job)
    db.flush()
    return job


def claim(db: DbSession, job_types: Sequence[str]) -> Optional[JobRecord]:
    """Claim the oldest queued job of the given types. Safe with several workers."""
    stmt = (
        select(JobRecord)
        .where(JobRecord.status == "queued", JobRecord.type.in_(list(job_types)))
        .order_by(JobRecord.created_at, JobRecord.job_id)
        .limit(1)
        .with_for_update(skip_locked=True)
    )
    job = db.execute(stmt).scalars().first()
    if job is None:
        db.rollback()
        return None
    now = _now()
    job.status = "running"
    job.locked_at = now
    job.heartbeat_at = now
    job.attempts += 1
    db.commit()  #Releases the row lock; the status is now "running"
    return job


def heartbeat(db: DbSession, job_id: str) -> None:
    """Record that the worker is alive."""
    db.execute(update(JobRecord).where(JobRecord.job_id == job_id).values(heartbeat_at=_now()))
    db.commit()


def finish(db: DbSession, job_id: str, status: str, error: Optional[str] = None) -> None:
    """End a job as succeeded, failed or cancelled."""
    db.execute(update(JobRecord).where(JobRecord.job_id == job_id).values(status=status, error=error))
    db.commit()


def is_cancel_requested(db: DbSession, job_id: str) -> bool:
    """
    Read the cancel flag (a primary key lookup, cheap enough for every frame).

    Selecting a column is a fresh read under READ COMMITTED, so there is no need to
    end the transaction. Do not roll back here: the caller may hold pending writes.
    """
    value = db.execute(select(JobRecord.cancel_requested).where(JobRecord.job_id == job_id)).scalar_one_or_none()
    return bool(value)


def request_cancel_for_run(db: DbSession, run_id: str) -> int:
    """Set cancel_requested on the run's active jobs. Returns the number of jobs flagged."""
    result = db.execute(
        update(JobRecord)
        .where(JobRecord.run_id == run_id, JobRecord.status.in_(["queued", "running"]))
        .values(cancel_requested=True)
    )
    return result.rowcount or 0


def sweep_stale(db: DbSession, now: Optional[datetime] = None) -> list[str]:
    """
    Fail running jobs whose heartbeat is older than 60 s (never retried).

    A run job takes its run down with it. An incident job never fails the run: a stale
    `investigate_incident` leaves its incident `analysis_incomplete` (the run is then
    finalized if nothing else is outstanding). A stale `verify_incident` changes nothing
    else: the incident keeps its provisional priority and investigation continues.
    A stale `prepare_video` marks its still-preparing video `failed` (label `stale`) and
    deletes the raw upload, so an unredacted original never outlives its worker.
    """
    cutoff = (now or _now()) - timedelta(seconds=STALE_AFTER_SECONDS)
    stale = db.execute(
        select(JobRecord).where(JobRecord.status == "running", JobRecord.heartbeat_at < cutoff)
    ).scalars().all()
    ids = []
    finalize = set()
    discard = []
    for job in stale:
        job.status, job.error = "failed", "worker heartbeat lost"
        if job.type == PREPARE_VIDEO_JOB:
            if job.session_id and _fail_preparing_video(db, job.session_id):
                discard.append(job.session_id)
        elif job.type in INCIDENT_JOB_TYPES:
            incident = db.get(IncidentRecord, job.incident_id) if job.incident_id else None
            if (job.type == "investigate_incident" and incident is not None
                    and incident.status in {"pending_analysis", "analyzing"}):
                incident.status = "analysis_incomplete"
                finalize.add(incident.run_id)
        elif job.run_id:
            run = db.get(AnalysisRunRecord, job.run_id)
            if run is not None and run.status in {"queued", "processing", "investigating"}:
                run.status, run.error, run.finished_at = "failed", "worker heartbeat lost", _now()
        ids.append(job.job_id)
    db.commit()
    for session_id in discard:
        files.discard_upload(session_id)
    for run_id in finalize:
        finalize_run_if_done(db, run_id)
    return ids


def _fail_preparing_video(db: DbSession, session_id: str) -> bool:
    """Mark the session's video failed if it is still preparing. True when it was."""
    video = db.execute(select(VideoRecord).where(VideoRecord.session_id == session_id)).scalar_one_or_none()
    if video is None or video.status != "preparing":
        return False
    video.status, video.preparation_error = "failed", STALE_PREPARATION_LABEL
    return True
