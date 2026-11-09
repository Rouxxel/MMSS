"""
#############################################################################
### Reviews service
###
### @file reviews_service.py
### @author Sebastian Russo
### @date 2026
#############################################################################

Records human review actions. Reviews are append-only: rows are inserted and never updated
or deleted. Acknowledge and dismiss change the incident status; annotate does not. An
incident that is still being analyzed cannot be reviewed.
"""

#Third-party imports
from sqlalchemy import select
from sqlalchemy.orm import Session as DbSession

from src.models.enums import IncidentStatus, ReviewAction
from src.models.review import Review, ReviewCreate, ReviewResponse
from src.resources.db.models import IncidentRecord, ReviewRecord
from src.utils.custom_logger import log_handler
from src.utils.ids import new_id
from src.utils.problem_details import MmssError

REVIEWABLE = {"awaiting_human_review", "analysis_incomplete", "acknowledged", "dismissed"}
NEW_STATUS = {ReviewAction.ACKNOWLEDGE: "acknowledged", ReviewAction.DISMISS: "dismissed"}


def to_review(rec: ReviewRecord) -> Review:
    """ORM row to API model."""
    return Review(
        review_id=rec.review_id, incident_id=rec.incident_id, action=rec.action, dismiss_reason=rec.dismiss_reason,
        note=rec.note, reviewer_name=rec.reviewer_name, created_at=rec.created_at,
    )


def list_reviews(db: DbSession, incident_id: str) -> list[Review]:
    """Reviews of an incident, oldest first."""
    rows = db.execute(select(ReviewRecord).where(ReviewRecord.incident_id == incident_id)
                      .order_by(ReviewRecord.created_at, ReviewRecord.review_id)).scalars()
    return [to_review(r) for r in rows]


def create_review(db: DbSession, incident_id: str, body: ReviewCreate) -> ReviewResponse:
    """Append a review and apply its status change."""
    incident = db.get(IncidentRecord, incident_id)
    if incident is None:
        raise MmssError("not-found", 404, "Incident not found.")
    if incident.status not in REVIEWABLE:
        raise MmssError("incident-not-reviewable", 409,
                        "This incident is still being analyzed and cannot be reviewed yet.")
    rec = ReviewRecord(
        review_id=new_id("rev"), incident_id=incident_id, action=body.action.value,
        dismiss_reason=body.dismiss_reason.value if body.dismiss_reason else None,
        note=body.note, reviewer_name=body.reviewer_name,
    )
    db.add(rec)
    if body.action in NEW_STATUS:
        incident.status = NEW_STATUS[body.action]
    db.commit()
    db.refresh(rec)
    log_handler.info(f"Review recorded incident_id={incident_id} action={body.action.value}")
    return ReviewResponse(review=to_review(rec), incident_status=IncidentStatus(incident.status))
