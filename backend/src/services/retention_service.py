"""
#############################################################################
### Retention service
###
### @file retention_service.py
### @author Sebastian Russo
### @date 2026
#############################################################################

Daily sweep run by the worker: deletes LIVE runs that finished more than `RETENTION_DAYS` ago
(their rows cascade) together with their files. File-mode runs and recent live runs are never
touched. Uploaded test clips are removed only when their session is deleted.
"""

#Native imports
from datetime import datetime, timedelta, timezone
from typing import Optional

#Third-party imports
from sqlalchemy import select
from sqlalchemy.orm import Session as DbSession

#Other files imports
from src.core_specs.configuration.settings import get_settings
from src.resources.db.models import AnalysisRunRecord
from src.resources.storage import files
from src.utils.custom_logger import log_handler

FINISHED = ("completed", "completed_with_errors", "failed", "cancelled")


def sweep_live_data(db: DbSession, now: Optional[datetime] = None, days: Optional[int] = None) -> int:
    """Delete old finished live runs. Returns the number of runs removed."""
    keep_days = get_settings().retention_days if days is None else days
    cutoff = (now or datetime.now(timezone.utc)) - timedelta(days=keep_days)
    runs = db.execute(select(AnalysisRunRecord).where(
        AnalysisRunRecord.mode == "live", AnalysisRunRecord.status.in_(FINISHED),
        AnalysisRunRecord.finished_at.is_not(None), AnalysisRunRecord.finished_at < cutoff)).scalars().all()
    removed = 0
    for run in runs:
        try:
            files.delete_run_files(run.session_id, run.run_id)
        except OSError as exc:
            log_handler.error(f"Retention could not delete files run_id={run.run_id} error={type(exc).__name__}")
            continue  #Keep the rows so the next sweep tries again
        db.delete(run)
        removed += 1
    db.commit()
    if removed:
        log_handler.info(f"Retention sweep removed live runs count={removed}")
    return removed
