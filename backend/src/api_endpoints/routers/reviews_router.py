"""
#############################################################################
### Reviews router
###
### @file reviews_router.py
### @author Sebastian Russo
### @date 2026
#############################################################################

Record a human review action (acknowledge, dismiss, annotate). Reviews are
append-only. Stub data until B4.7.
"""

#Third-party imports
from fastapi import APIRouter, Request

#Other files imports
from src.api_endpoints.routers.shared import ERROR_RESPONSES
from src.models.enums import IncidentStatus
from src.models.id_types import IncidentId
from src.models.review import ReviewCreate, ReviewResponse
from src.services import contract_stubs
from src.utils.limiter import limiter as SlowLimiter
from src.utils.route_config import limit_for, resource_cfg, route_path

"""API ROUTER-----------------------------------------------------------"""
cfg = resource_cfg("reviews")
router = APIRouter(prefix=cfg["endpoint_prefix"], tags=[cfg["endpoint_tag"]], responses=ERROR_RESPONSES)


@router.post(route_path("reviews", "create"), response_model=ReviewResponse, status_code=201)
@SlowLimiter.limit(limit_for("reviews", "create"))
def create_review(request: Request, incident_id: IncidentId, body: ReviewCreate) -> ReviewResponse:
    """Append a review to an incident."""
    return ReviewResponse(review=contract_stubs.review(), incident_status=IncidentStatus.DISMISSED)
