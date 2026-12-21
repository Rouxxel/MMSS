"""
#############################################################################
### Runs service
###
### @file runs_service.py
### @author Sebastian Russo
### @date 2026
#############################################################################

Start, cancel, list and report on analysis runs. Starting a run snapshots the full
configuration (settings, zones, detector bank, redaction) so later changes never
alter past runs, then enqueues an `analyze_run` job for the worker.
"""

#Native imports
from typing import Optional

#Third-party imports
from sqlalchemy import select
from sqlalchemy.orm import Session as DbSession

#Other files imports
from src.core_specs.configuration.settings import get_settings, mmss_config
from src.jobs import queue
from src.models.run import (
    AlertsConfig, AnalysisRun, AnalyzeRequest, DetectorBankEntry, RedactionConfig, RedactionStats,
    RunConfig, RunCounts, RunList, RunProgress, RunStatusResponse, VerificationConfig,
)
from src.orchestration.run_state import outstanding_count
from src.redaction import factory as redaction_factory
from src.resources.db.models import AnalysisRunRecord, JobRecord, VideoRecord
from src.services import detectors_service
from src.services.sessions_service import require_session
from src.services.video_service import require_video_ready
from src.services.zones_service import zone_models
from src.utils.custom_logger import log_handler
from src.utils.ids import new_id
from src.utils.problem_details import MmssError

ACTIVE_STATUSES = ("queued", "processing", "investigating")
#Weapon-like candidates start with stricter thresholds than people: a wrong candidate costs an operator's time
DEFAULT_THRESHOLDS = {"firearm_candidate": 0.55, "bladed_candidate": 0.6, "blunt_candidate": 0.6}


def _detector_bank(requested: Optional[list[str]]) -> list[DetectorBankEntry]:
    """Effective detector bank for the snapshot. Unknown or unavailable detectors are refused."""
    try:
        entries = detectors_service.bank_entries(requested)
    except KeyError as exc:
        raise MmssError("detector-unavailable", 422, f"Detector '{exc.args[0]}' is not available.") from exc
    if not any(e.name == "general" for e in entries):
        raise MmssError("detector-unavailable", 422, "The general detector is not available (weights missing).")
    return entries

def build_config(db: DbSession, session_id: str, body: Optional[AnalyzeRequest], source_fps: float) -> RunConfig:
    """Snapshot of everything that influences the run."""
    settings = get_settings()
    pipeline = mmss_config["pipeline"]
    body = body or AnalyzeRequest()
    sampling = body.sampling_fps if body.sampling_fps is not None else settings.default_sampling_fps
    sampling = min(max(sampling, pipeline["sampling_fps_min"]), source_fps)
    return RunConfig(
        sampling_fps=sampling,
        confidence_threshold=body.confidence_threshold
        if body.confidence_threshold is not None else settings.default_confidence_threshold,
        thresholds={**DEFAULT_THRESHOLDS, **(body.thresholds or {})},
        entry_confirm_frames=pipeline["entry_confirm_frames"],
        exit_confirm_frames=pipeline["exit_confirm_frames"],
        track_lost_timeout_seconds=pipeline["track_lost_timeout_seconds"],
        confirm_k=settings.confirm_k, confirm_m=settings.confirm_m,
        clear_after_seconds=pipeline["clear_after_seconds"],
        zones=zone_models(db, session_id),
        detector_bank=_detector_bank(body.detectors),
        tracker="bytetrack", pipeline_version=mmss_config["pipeline_version"],
        redaction=RedactionConfig(
            face_model="yunet", plate_mode="model" if settings.plate_model else "fallback",
            padding=settings.redaction_padding, hold_frames=settings.redaction_hold_frames,
        ),
        verification=VerificationConfig(
            crop_redetect=settings.verify_crop_redetect, vlm_enabled=settings.vlm_enabled,
            vlm_model=settings.vlm_model_or_none,
        ),
        alerts=AlertsConfig(webhook_enabled=settings.webhook_configured),
        llm_enabled=settings.llm_enabled, llm_model=settings.llm_model_or_none,
    )


def to_run(rec: AnalysisRunRecord) -> AnalysisRun:
    """ORM row to API model."""
    percent = None
    if rec.frames_total:
        percent = round(min(100.0, rec.frames_processed * 100.0 / rec.frames_total), 1)
    return AnalysisRun(
        run_id=rec.run_id, session_id=rec.session_id, mode=rec.mode, status=rec.status,
        config=RunConfig.model_validate(rec.config),
        progress=RunProgress(
            frames_total=rec.frames_total, frames_processed=rec.frames_processed,
            frames_failed=rec.frames_failed, percent=percent,
        ),
        counts=RunCounts(detections=rec.detections_count, events=rec.events_count, incidents=rec.incidents_count),
        redaction_stats=_stats(rec), error=rec.error, started_at=rec.started_at, finished_at=rec.finished_at,
    )


def _stats(rec: AnalysisRunRecord) -> RedactionStats:
    return RedactionStats(
        frames_redacted=rec.frames_redacted, frames_dropped=rec.frames_dropped,
        faces_blurred=rec.faces_blurred, plates_blurred=rec.plates_blurred,
    )


def require_run(db: DbSession, run_id: str) -> AnalysisRunRecord:
    """Load a run or raise not-found."""
    rec = db.get(AnalysisRunRecord, run_id)
    if rec is None:
        raise MmssError("not-found", 404, "Run not found.")
    return rec


def start_run(db: DbSession, session_id: str, body: Optional[AnalyzeRequest]) -> AnalysisRun:
    """Create a run and enqueue its job."""
    session = require_session(db, session_id)
    video = db.execute(select(VideoRecord).where(VideoRecord.session_id == session_id)).scalar_one_or_none()
    zones = zone_models(db, session_id)
    if video is None or not zones:
        raise MmssError("session-not-ready", 409, "The session needs a video and at least one zone.")
    require_video_ready(video.status)
    active = db.execute(
        select(AnalysisRunRecord.run_id).where(
            AnalysisRunRecord.session_id == session_id, AnalysisRunRecord.status.in_(ACTIVE_STATUSES)
        )
    ).first()
    if active:
        raise MmssError("run-active", 409, "Another run is already active for this session.")
    if not redaction_factory.face_model_available():
        raise MmssError("redaction-unavailable", 503, "The face model is not available, so no run can start.")
    config = build_config(db, session_id, body, video.fps)
    rec = AnalysisRunRecord(
        run_id=new_id("run"), session_id=session_id, mode="file", status="queued",
        config=config.model_dump(mode="json"),
    )
    db.add(rec)
    db.flush()
    queue.enqueue(db, "analyze_run", run_id=rec.run_id)
    session.latest_run_id = rec.run_id
    session.status = "processing"
    db.commit()
    db.refresh(rec)
    log_handler.info(f"Run queued run_id={rec.run_id} session_id={session_id}")
    return to_run(rec)


def cancel_run(db: DbSession, run_id: str) -> AnalysisRun:
    """Request cancellation of an active run."""
    rec = require_run(db, run_id)
    if rec.status not in ACTIVE_STATUSES:
        raise MmssError("run-not-active", 409, "This run is not active.")
    flagged = queue.request_cancel_for_run(db, run_id)
    if rec.status == "queued" and flagged:  #Not claimed yet: cancel immediately
        job = db.execute(select(JobRecord).where(JobRecord.run_id == run_id)).scalars().first()
        if job is not None and job.status == "queued":
            job.status = "cancelled"
            rec.status = "cancelled"
    db.commit()
    db.refresh(rec)
    return to_run(rec)


def list_runs(db: DbSession, session_id: str) -> RunList:
    """Runs of a session, newest first."""
    require_session(db, session_id)
    rows = db.execute(
        select(AnalysisRunRecord).where(AnalysisRunRecord.session_id == session_id)
        .order_by(AnalysisRunRecord.run_id.desc())
    ).scalars()
    return RunList(items=[to_run(r) for r in rows])


def run_status(db: DbSession, session_id: str, run_id: Optional[str]) -> RunStatusResponse:
    """Status of the given run, or the latest one."""
    session = require_session(db, session_id)
    rid = run_id or session.latest_run_id
    if rid is None:
        raise MmssError("not-found", 404, "This session has no runs yet.")
    rec = require_run(db, rid)
    if rec.session_id != session_id:
        raise MmssError("not-found", 404, "Run not found.")
    run = to_run(rec)
    return RunStatusResponse(
        run_id=rec.run_id, status=run.status, mode=run.mode, progress=run.progress,
        current_video_timestamp_seconds=rec.current_video_timestamp, counts=run.counts,
        incidents_pending_analysis=outstanding_count(db, rec.run_id), redaction=run.redaction_stats, error=rec.error,
    )
