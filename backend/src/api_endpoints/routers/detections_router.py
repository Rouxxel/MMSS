"""
#############################################################################
### Detections router
###
### @file detections_router.py
### @author Sebastian Russo
### @date 2026
#############################################################################

Detections grouped by frame for a time window (at most 60 seconds), used by the
video overlay. Stub data until B3.7.
"""

#Third-party imports
from fastapi import APIRouter, Depends, Query, Request
from sqlalchemy.orm import Session as DbSession

#Other files imports
from src.api_endpoints.routers.shared import ERROR_RESPONSES
from src.core_specs.configuration.settings import mmss_config
from src.models.detection import DetectionsResponse
from src.models.id_types import RunId, SessionId
from src.resources.db.session import get_db
from src.services import results_service
from src.utils.limiter import limiter as SlowLimiter
from src.utils.problem_details import MmssError
from src.utils.route_config import limit_for, resource_cfg, route_path

"""API ROUTER-----------------------------------------------------------"""
cfg = resource_cfg("detections")
router = APIRouter(prefix=cfg["endpoint_prefix"], tags=[cfg["endpoint_tag"]], responses=ERROR_RESPONSES)


@router.get(route_path("detections", "list"), response_model=DetectionsResponse)
@SlowLimiter.limit(limit_for("detections", "list"))
def list_detections(
    request: Request,
    session_id: SessionId,
    run_id: RunId | None = Query(default=None),
    from_seconds: float = Query(default=0.0, ge=0),
    to_seconds: float = Query(default=30.0, gt=0),
    db: DbSession = Depends(get_db),
) -> DetectionsResponse:
    """Detections for the window [from_seconds, to_seconds]."""
    window = to_seconds - from_seconds
    max_window = mmss_config["limits"]["detections_window_seconds"]
    if window <= 0 or window > max_window:
        raise MmssError(
            "validation", 422, f"The window must be between 0 and {max_window} seconds long.",
            errors=[{"field": "to_seconds", "message": "window too large or empty", "type": "window"}],
        )
    return results_service.list_detections(db, session_id, run_id, from_seconds, to_seconds)
