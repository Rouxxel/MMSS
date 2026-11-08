"""
#############################################################################
### Review contracts
###
### @file review.py
### @author Sebastian Russo
### @date 2026
#############################################################################

Human review actions. Reviews are append-only: acknowledge, dismiss (with a
reason), or annotate (with a note). Reviewer names are free text because the
MVP has no accounts.
"""

#Native imports
from typing import Optional

#Third-party imports
from pydantic import AwareDatetime, Field, model_validator

#Other files imports
from src.models.base import MmssModel
from src.models.enums import DismissReason, IncidentStatus, ReviewAction
from src.models.id_types import IncidentId, ReviewId

"""REVIEW MODELS-----------------------------------------------------------"""
class ReviewCreate(MmssModel):
    action: ReviewAction
    dismiss_reason: Optional[DismissReason] = None
    note: Optional[str] = Field(default=None, max_length=2000)
    reviewer_name: str = Field(min_length=1, max_length=80)

    @model_validator(mode="after")
    def _rules(self) -> "ReviewCreate":
        if self.action == ReviewAction.DISMISS and self.dismiss_reason is None:
            raise ValueError("dismiss_reason is required when action is dismiss")
        if self.action != ReviewAction.DISMISS and self.dismiss_reason is not None:
            raise ValueError("dismiss_reason must be empty unless action is dismiss")
        if self.action == ReviewAction.ANNOTATE and not (self.note and self.note.strip()):
            raise ValueError("note is required when action is annotate")
        return self


class Review(ReviewCreate):
    review_id: ReviewId
    incident_id: IncidentId
    created_at: AwareDatetime


class ReviewResponse(MmssModel):
    review: Review
    incident_status: IncidentStatus
