"""
#############################################################################
### Run state after investigation
###
### @file run_state.py
### @author Sebastian Russo
### @date 2026
#############################################################################

A run moves `processing` -> `investigating` when all frames are done and incidents still
await analysis, then to `completed` (or `completed_with_errors` when an investigation
ended incomplete) once none are outstanding. Failed and cancelled runs keep their status.
"""

#Native imports
from datetime import datetime, timezone

#Third-party imports
from sqlalchemy import func, select
from sqlalchemy.orm import Session as DbSession

from src.resources.db.models import AnalysisRunRecord, IncidentRecord

OUTSTANDING = ("open", "pending_analysis", "analyzing")


def outstanding_count(db: DbSession, run_id: str) -> int:
    """Incidents of the run that still wait for or undergo analysis."""
    return db.execute(select(func.count()).select_from(IncidentRecord).where(
        IncidentRecord.run_id == run_id, IncidentRecord.status.in_(OUTSTANDING))).scalar_one()


def finalize_run_if_done(db: DbSession, run_id: str) -> None:
    """Complete an `investigating` run when no incident is outstanding."""
    run = db.get(AnalysisRunRecord, run_id)
    if run is None or run.status != "investigating" or outstanding_count(db, run_id):
        return
    incomplete = db.execute(select(func.count()).select_from(IncidentRecord).where(
        IncidentRecord.run_id == run_id, IncidentRecord.status == "analysis_incomplete")).scalar_one()
    run.status = "completed_with_errors" if incomplete else "completed"
    run.finished_at = run.finished_at or datetime.now(timezone.utc)
    db.commit()
