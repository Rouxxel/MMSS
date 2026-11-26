"""
#############################################################################
### Job queue tests
###
### @file test_jobs.py
### @author Sebastian Russo
### @date 2026
#############################################################################

Claiming, competing sessions (SKIP LOCKED), cancel flag, heartbeat and the stale sweep.
These tests commit, so they clean up their own rows.
"""

#Native imports
from datetime import datetime, timedelta, timezone

#Third-party imports
import pytest
from sqlalchemy import delete
from sqlalchemy.orm import Session as DbSession

#Other files imports
from src.jobs import queue
from src.resources.db.models import AnalysisRunRecord, IncidentRecord, JobRecord, SessionRecord
from src.utils.ids import new_id


@pytest.fixture()
def clean_jobs(db_engine):
    """Jobs table emptied before and after (these tests commit for real)."""
    with DbSession(db_engine) as db:
        db.execute(delete(JobRecord))
        db.commit()
    yield db_engine
    with DbSession(db_engine) as db:
        db.execute(delete(JobRecord))
        db.execute(delete(AnalysisRunRecord))
        db.execute(delete(SessionRecord))
        db.commit()


def test_claim_returns_oldest_and_marks_running(clean_jobs):
    with DbSession(clean_jobs) as db:
        first = queue.enqueue(db, "analyze_run")
        queue.enqueue(db, "analyze_run")
        db.commit()
        first_id = first.job_id
    with DbSession(clean_jobs) as db:
        job = queue.claim(db, ["analyze_run"])
        assert job.job_id == first_id and job.status == "running" and job.attempts == 1
        assert job.heartbeat_at is not None
    with DbSession(clean_jobs) as db:
        assert queue.claim(db, ["live_run"]) is None  #Other types are untouched


def test_two_sessions_never_claim_the_same_job(clean_jobs):
    with DbSession(clean_jobs) as db:
        queue.enqueue(db, "analyze_run")
        db.commit()
    with DbSession(clean_jobs) as first, DbSession(clean_jobs) as second:
        a = queue.claim(first, ["analyze_run"])
        b = queue.claim(second, ["analyze_run"])
        assert a is not None and b is None


def test_competing_claims_with_lock_held(clean_jobs):
    """While one session holds the row lock mid-claim, the other skips it instead of waiting."""
    with DbSession(clean_jobs) as db:
        queue.enqueue(db, "analyze_run")
        queue.enqueue(db, "analyze_run")
        db.commit()
    from sqlalchemy import select  # pylint: disable=import-outside-toplevel
    with DbSession(clean_jobs) as holder, DbSession(clean_jobs) as other:
        locked = holder.execute(
            select(JobRecord).where(JobRecord.status == "queued").order_by(JobRecord.created_at, JobRecord.job_id)
            .limit(1).with_for_update(skip_locked=True)
        ).scalars().first()
        claimed = queue.claim(other, ["analyze_run"])
        assert claimed is not None and claimed.job_id != locked.job_id
        holder.rollback()


def test_finish_and_cancel_flag(clean_jobs):
    with DbSession(clean_jobs) as db:
        session = SessionRecord(session_id=new_id("ses"), name="s", camera_id="C1", location="")
        db.add(session)
        db.flush()
        run = AnalysisRunRecord(run_id=new_id("run"), session_id=session.session_id, config={})
        db.add(run)
        db.flush()
        job = queue.enqueue(db, "analyze_run", run_id=run.run_id)
        db.commit()
        job_id, run_id = job.job_id, run.run_id
    with DbSession(clean_jobs) as db:
        assert queue.is_cancel_requested(db, job_id) is False
        assert queue.request_cancel_for_run(db, run_id) == 1
        db.commit()
    with DbSession(clean_jobs) as db:
        assert queue.is_cancel_requested(db, job_id) is True
        queue.finish(db, job_id, "cancelled")
        assert db.get(JobRecord, job_id).status == "cancelled"


def test_stale_sweep_fails_job_and_run(clean_jobs):
    with DbSession(clean_jobs) as db:
        session = SessionRecord(session_id=new_id("ses"), name="s", camera_id="C1", location="")
        db.add(session)
        db.flush()
        run = AnalysisRunRecord(run_id=new_id("run"), session_id=session.session_id, config={}, status="processing")
        db.add(run)
        db.flush()
        job = queue.enqueue(db, "analyze_run", run_id=run.run_id)
        db.commit()
        job_id, run_id = job.job_id, run.run_id
    with DbSession(clean_jobs) as db:
        queue.claim(db, ["analyze_run"])
    with DbSession(clean_jobs) as db:
        assert queue.sweep_stale(db) == []  #Fresh heartbeat
        failed = queue.sweep_stale(db, now=datetime.now(timezone.utc) + timedelta(seconds=120))
        assert failed == [job_id]
        assert db.get(AnalysisRunRecord, run_id).status == "failed"
        assert db.get(JobRecord, job_id).error == "worker heartbeat lost"


def _stale_incident_job(engine, job_type, run_status="investigating"):
    """A running incident job with an incident in `analyzing`; returns (job_id, incident_id, run_id)."""
    with DbSession(engine) as db:
        session = SessionRecord(session_id=new_id("ses"), name="s", camera_id="C1", location="")
        db.add(session)
        db.flush()
        run = AnalysisRunRecord(run_id=new_id("run"), session_id=session.session_id, config={}, status=run_status)
        db.add(run)
        db.flush()
        incident = IncidentRecord(
            incident_id=new_id("inc"), run_id=run.run_id, session_id=session.session_id, camera_id="C1", title="t",
            rule_id="prolonged_presence", subject_key="z:1", start_event_id=new_id("evt"), rules_triggered=[],
            start_seconds=1.0, status="analyzing", event_ids=[], uncertainties=[], evidence_frames=[])
        db.add(incident)
        db.flush()
        job = queue.enqueue(db, job_type, run_id=run.run_id, incident_id=incident.incident_id)
        db.commit()
        ids = (job.job_id, incident.incident_id, run.run_id)
    with DbSession(engine) as db:
        queue.claim(db, [job_type])
    return ids


def test_stale_investigation_leaves_incident_analysis_incomplete(clean_jobs):
    job_id, incident_id, run_id = _stale_incident_job(clean_jobs, "investigate_incident")
    with DbSession(clean_jobs) as db:
        assert queue.sweep_stale(db, now=datetime.now(timezone.utc) + timedelta(seconds=120)) == [job_id]
    with DbSession(clean_jobs) as db:
        assert db.get(IncidentRecord, incident_id).status == "analysis_incomplete"
        assert db.get(JobRecord, job_id).error == "worker heartbeat lost"
        assert db.get(AnalysisRunRecord, run_id).status == "completed_with_errors"  #The run is not failed


def test_stale_verification_does_not_fail_run_or_incident(clean_jobs):
    job_id, incident_id, run_id = _stale_incident_job(clean_jobs, "verify_incident", run_status="processing")
    with DbSession(clean_jobs) as db:
        assert queue.sweep_stale(db, now=datetime.now(timezone.utc) + timedelta(seconds=120)) == [job_id]
    with DbSession(clean_jobs) as db:
        assert db.get(JobRecord, job_id).status == "failed"
        assert db.get(IncidentRecord, incident_id).status == "analyzing"
        assert db.get(AnalysisRunRecord, run_id).status == "processing"
