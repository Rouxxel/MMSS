"""
#############################################################################
### Reports service
###
### @file reports_service.py
### @author Sebastian Russo
### @date 2026
#############################################################################

Reads the stored report and adds the current human reviews. The Markdown version is rendered
on request from the stored structured report.
"""

#Third-party imports
from sqlalchemy import select
from sqlalchemy.orm import Session as DbSession

from src.investigation.report import render_markdown
from src.models.report import IncidentReport
from src.resources.db.models import ReportRecord
from src.services.reviews_service import list_reviews
from src.utils.problem_details import MmssError


def get_report(db: DbSession, incident_id: str) -> IncidentReport:
    """The report with reviews appended. 404 when no report exists yet."""
    rec = db.execute(select(ReportRecord).where(ReportRecord.incident_id == incident_id)).scalar_one_or_none()
    if rec is None:
        raise MmssError("not-found", 404, "No report exists for this incident yet.")
    report = IncidentReport.model_validate(rec.body)
    return report.model_copy(update={"human_review": list_reviews(db, incident_id)})


def get_markdown(db: DbSession, incident_id: str) -> str:
    """The report rendered as Markdown."""
    return render_markdown(get_report(db, incident_id))
