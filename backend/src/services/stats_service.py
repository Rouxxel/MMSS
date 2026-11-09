"""
#############################################################################
### Stats service
###
### @file stats_service.py
### @author Sebastian Russo
### @date 2026
#############################################################################

Dashboard totals. Alerts and live runs arrive in later phases and are zero until then.
"""

#Third-party imports
from sqlalchemy import func, select
from sqlalchemy.orm import Session as DbSession

#Other files imports
from src.models.system import Stats
from src.services import alerts_service
from src.resources.db.models import AnalysisRunRecord, EventRecord, IncidentRecord, SessionRecord, VideoRecord


def _count(db: DbSession, stmt) -> int:
    return db.execute(select(func.count()).select_from(stmt.subquery())).scalar_one()


def get_stats(db: DbSession) -> Stats:
    """Totals for the Overview page."""
    return Stats(
        sessions=_count(db, select(SessionRecord.session_id)),
        videos_processed=_count(db, select(VideoRecord.video_id)),
        events=_count(db, select(EventRecord.event_id)),
        incidents_awaiting_review=_count(
            db, select(IncidentRecord.incident_id).where(IncidentRecord.status == "awaiting_human_review")),
        active_runs=_count(db, select(AnalysisRunRecord.run_id).where(
            AnalysisRunRecord.status.in_(["queued", "processing", "investigating"]), AnalysisRunRecord.mode == "file")),
        live_runs=0, active_alerts=alerts_service.count_active(db), recent_activity=[],
    )
