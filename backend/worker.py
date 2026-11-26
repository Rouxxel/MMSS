"""
#############################################################################
### Worker entry point
###
### @file worker.py
### @author Sebastian Russo
### @date 2026
#############################################################################

Runs one polling loop per job type in its own thread, plus a stale-job sweep.
Start from backend/ (`python worker.py`), because the configuration loader uses a
path relative to the working directory. `analyze_run` is implemented; the other
job types are stubs until their phases.
"""

#Native imports
import signal
from datetime import datetime, timezone
from functools import lru_cache
import threading
import time
from typing import Callable, Optional

#Third-party imports
from dotenv import load_dotenv
load_dotenv()

#Other files imports
from src.core_specs.configuration.settings import get_settings
from src.jobs import queue
from src.jobs.heartbeat import HeartbeatThread
from src.llm.client import build_llm_client
from src.orchestration.orchestrator import investigate_incident
from src.orchestration.run_state import finalize_run_if_done
from src.perception.bank import build_bank
from src.perception.tracking import ByteTrackAdapter
from src.pipeline.run_analysis import run_analysis
from src.redaction.factory import build_redactor
from src.models.run import RunConfig
from src.pipeline.run_analysis import LiveHooks
from src.resources.db.models import AnalysisRunRecord, IncidentRecord, JobRecord, SessionRecord, SourceRecord
from src.services import retention_service
from src.services.live_service import LiveViewWriter
from src.sources.secrets import decrypt_url
from src.video.live import LatestFrameReader, LiveSource, capture_for
from src.resources.db.session import get_session_factory
from src.utils import log_context
from src.utils.custom_logger import log_handler
from src.verification.service import verify_incident
from src.verification.verifiers import build_second_opinion, build_vision_client
from src.verification.vision_client import AnswerCache, RateLimiter
from src.utils.secure_file_io import set_allowed_root

POLL_SECONDS = 1.0
FIRST_FRAME_WAIT_SECONDS = 30.0
RUN_JOB_TYPES = ('analyze_run', 'live_run')
RETENTION_SECONDS = 24 * 3600.0
SWEEP_SECONDS = 30.0
STOP = threading.Event()


def _session():
    """A new database session (context manager)."""
    return get_session_factory()()


@lru_cache(maxsize=1)
def cached_bank():
    """The detector bank is built once per process so the model loads only once."""
    return build_bank()


def handle_analyze_run(job: JobRecord) -> str:
    """Process an analyze_run job. Returns the job's final status."""
    try:
        redactor = build_redactor()
    except Exception as exc:  # pylint: disable=broad-exception-caught
        raise RuntimeError("The face model could not be loaded; the run cannot start.") from exc
    bank = cached_bank()
    final = run_analysis(
        _session, job.run_id, job.job_id, redactor, bank,
        lambda cfg: ByteTrackAdapter(cfg.sampling_fps, cfg.confidence_threshold, cfg.track_lost_timeout_seconds),
    )
    return "cancelled" if final == "cancelled" else ("succeeded" if final == "completed" else "failed")


def handle_investigate_incident(job: JobRecord) -> str:
    """Run the agent workflow for one incident (text model optional)."""
    with _session() as db:
        investigate_incident(db, job.incident_id, build_llm_client())
    return "succeeded"


@lru_cache(maxsize=1)
def cached_second_opinion():
    """The second-opinion detector is built once per process."""
    return build_second_opinion()


@lru_cache(maxsize=1)
def cached_vision():
    """The vision client (None unless enabled), with a shared rate limiter and answer cache."""
    settings = get_settings()
    return build_vision_client(), RateLimiter(settings.vlm_max_calls_per_minute), AnswerCache()


def handle_verify_incident(job: JobRecord) -> str:
    """Verify a candidate with a second opinion and create the incident's alert."""
    client, limiter, cache = cached_vision()
    with _session() as db:
        verify_incident(db, job.incident_id, cached_second_opinion(), client, limiter, cache)
    return "succeeded"


def handle_live_run(job: JobRecord) -> str:
    """Run the pipeline on a live source until a stop request. Raw frames stay in memory only."""
    settings = get_settings()
    with _session() as db:
        run = db.get(AnalysisRunRecord, job.run_id)
        session = db.get(SessionRecord, run.session_id)
        source = db.get(SourceRecord, session.source_id)
        token, kind, config = source.url_encrypted, source.kind, RunConfig.model_validate(run.config)
        run_id = run.run_id
    try:
        redactor = build_redactor()
    except Exception as exc:  # pylint: disable=broad-exception-caught
        raise RuntimeError("The face model could not be loaded; the run cannot start.") from exc
    bank = cached_bank()
    reader = LatestFrameReader(lambda: decrypt_url(token), settings.live_max_frame_age_seconds,
                               settings.live_offline_after_seconds, 0.5 / max(config.sampling_fps, 0.5),
                               capture_for(kind))
    reader.start()
    cancel_state = {"at": 0.0, "value": False}

    def should_stop() -> bool:
        """Poll the cancel flag at most once per second."""
        if time.monotonic() - cancel_state["at"] >= 1.0:
            cancel_state["at"] = time.monotonic()
            with _session() as db:
                cancel_state["value"] = queue.is_cancel_requested(db, job.job_id)
        return cancel_state["value"] or STOP.is_set()

    try:
        deadline = time.monotonic() + FIRST_FRAME_WAIT_SECONDS
        first = None
        while first is None and time.monotonic() < deadline and not should_stop():
            first = reader.latest(max_age=1e9)
            time.sleep(0.1)
        if first is None:
            with _session() as db:
                db.get(AnalysisRunRecord, run_id).error = "The camera source did not deliver a frame."
                db.commit()
            return "failed" if not should_stop() else "cancelled"
        height, width = first.image.shape[:2]
        del first  #Not kept: the sampler pulls the latest frame itself
        with _session() as db:
            rec = db.get(AnalysisRunRecord, run_id)
            rec.frame_width, rec.frame_height = width, height
            db.commit()
        writer = LiveViewWriter(_session, run_id, [[tuple(p) for p in z.polygon] for z in config.zones], reader)
        live_source = LiveSource(reader, width, height, should_stop, settings.live_max_run_hours * 3600,
                                 fps=config.sampling_fps, on_idle=writer.health)

        def frame_hook(frame, detections, number):
            writer.dropped = live_source.dropped
            writer.frame(frame, detections, number, live_source.last_captured_at)

        hooks = LiveHooks(max(1, round(settings.live_preroll_seconds * config.sampling_fps)),
                          datetime.now(timezone.utc), frame_hook)
        final = run_analysis(
            _session, run_id, job.job_id, redactor, bank,
            lambda cfg: ByteTrackAdapter(cfg.sampling_fps, cfg.confidence_threshold, cfg.track_lost_timeout_seconds),
            source_factory=lambda db, rec: live_source, live=hooks)
        writer.clear()
        return "cancelled" if final == "cancelled" else ("succeeded" if final == "completed" else "failed")
    finally:
        reader.stop()


def sweep_retention() -> None:
    """Delete old live data once a day."""
    with _session() as db:
        retention_service.sweep_live_data(db)


def handle_stub(job: JobRecord) -> str:
    """Job types that arrive in later phases."""
    log_handler.warning(f"Job type not implemented yet job_id={job.job_id} type={job.type}")
    return "failed"


HANDLERS: dict[str, Callable[[JobRecord], str]] = {
    "analyze_run": handle_analyze_run,
    "verify_incident": handle_verify_incident,
    "investigate_incident": handle_investigate_incident,
    "live_run": handle_live_run,
}


def process_one(job_type: str) -> bool:
    """Claim and run at most one job of the given type. Returns True when a job ran."""
    with _session() as db:
        job = queue.claim(db, [job_type])
    if job is None:
        return False
    with log_context.bind(session_id=_session_id_of(job), run_id=job.run_id, incident_id=job.incident_id):
        log_handler.info(f"Job started job_id={job.job_id} type={job.type}")
        status, error = "failed", None
        try:
            with HeartbeatThread(_session, job.job_id):
                status = HANDLERS[job.type](job)
        except Exception as exc:  # pylint: disable=broad-exception-caught
            error = f"{type(exc).__name__}: {exc}"[:500]
            log_handler.error(f"Job failed job_id={job.job_id} error={type(exc).__name__}")
            if job.type in RUN_JOB_TYPES:  #An incident job that fails must not fail the whole run
                _fail_run(job)
        with _session() as db:
            queue.finish(db, job.job_id, status, error if status == "failed" else None)
    return True


def _session_id_of(job: JobRecord) -> Optional[str]:
    """The session a job belongs to, for log context only. Never raises."""
    try:
        with _session() as db:
            if job.run_id:
                run = db.get(AnalysisRunRecord, job.run_id)
                return run.session_id if run else None
            if job.incident_id:
                incident = db.get(IncidentRecord, job.incident_id)
                return incident.session_id if incident else None
    except Exception:  # pylint: disable=broad-exception-caught
        return None
    return None


def _fail_run(job: JobRecord) -> None:
    """Mark the job's run failed after an unexpected error."""
    if not job.run_id:
        return
    with _session() as db:
        run = db.get(AnalysisRunRecord, job.run_id)
        if run is not None and run.status not in {"completed", "cancelled", "failed"}:
            run.status = "failed"
            run.error = "The worker stopped with an error."
            run.finished_at = datetime.now(timezone.utc)
            db.commit()


def _fail_incident(job: JobRecord) -> None:
    """An investigation that raised leaves its incident analysis_incomplete (still reviewable)."""
    if not job.incident_id:
        return
    with _session() as db:
        incident = db.get(IncidentRecord, job.incident_id)
        if incident is not None and incident.status in {"pending_analysis", "analyzing"}:
            incident.status = "analysis_incomplete"
            db.commit()
            finalize_run_if_done(db, incident.run_id)


def job_loop(job_type: str) -> None:
    """Poll for jobs of one type until stopped."""
    while not STOP.is_set():
        try:
            if not process_one(job_type):
                STOP.wait(POLL_SECONDS)
        except Exception as exc:  # pylint: disable=broad-exception-caught
            log_handler.error(f"Worker loop error type={job_type} error={type(exc).__name__}")
            STOP.wait(POLL_SECONDS)


def sweep_loop() -> None:
    """Fail jobs whose worker died."""
    while not STOP.is_set():
        try:
            with _session() as db:
                failed = queue.sweep_stale(db)
            if failed:
                log_handler.warning(f"Stale jobs failed count={len(failed)}")
        except Exception as exc:  # pylint: disable=broad-exception-caught
            log_handler.error(f"Sweep error={type(exc).__name__}")
        STOP.wait(SWEEP_SECONDS)


def retention_loop() -> None:
    """Run the retention sweep daily."""
    while not STOP.is_set():
        try:
            sweep_retention()
        except Exception as exc:  # pylint: disable=broad-exception-caught
            log_handler.error(f"Retention error={type(exc).__name__}")
        STOP.wait(RETENTION_SECONDS)


def main() -> None:
    """Start the loops and wait for a stop signal."""
    settings = get_settings()
    set_allowed_root(str(settings.data_dir))
    settings.data_dir.mkdir(parents=True, exist_ok=True)
    signal.signal(signal.SIGTERM, lambda *_: STOP.set())
    signal.signal(signal.SIGINT, lambda *_: STOP.set())
    log_handler.info("Worker starting")
    threads = [threading.Thread(target=job_loop, args=(t,), name=f"loop-{t}", daemon=True) for t in HANDLERS]
    threads.append(threading.Thread(target=job_loop, args=("investigate_incident",), name="loop-investigate-2", daemon=True))  #Up to 2 in parallel
    threads.append(threading.Thread(target=sweep_loop, name="sweep", daemon=True))
    threads.append(threading.Thread(target=retention_loop, name="retention", daemon=True))
    for thread in threads:
        thread.start()
    while not STOP.is_set():
        time.sleep(0.5)
    log_handler.info("Worker stopping")


if __name__ == "__main__":
    main()
