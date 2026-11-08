"""
#############################################################################
### Stats service
###
### @file stats_service.py
### @author Sebastian Russo
### @date 2026
#############################################################################

Dashboard totals. Runs, events and incidents arrive in later phases and are zero
until then.
"""

#Third-party imports
from sqlalchemy import func, select
from sqlalchemy.orm import Session as DbSession

#Other files imports
from src.models.system import Stats
from src.resources.db.models import SessionRecord, VideoRecord


def get_stats(db: DbSession) -> Stats:
    """Totals for the Overview page."""
    sessions = db.execute(select(func.count()).select_from(SessionRecord)).scalar_one()
    videos = db.execute(select(func.count()).select_from(VideoRecord)).scalar_one()
    return Stats(
        sessions=sessions, videos_processed=videos, events=0, incidents_awaiting_review=0,
        active_runs=0, live_runs=0, active_alerts=0, recent_activity=[],
    )
