"""
#############################################################################
### Frames router
###
### @file frames_router.py
### @author Sebastian Russo
### @date 2026
#############################################################################

Sampled frames of a run, optionally annotated with the box of one track and the
zone. Frames are always redacted (faces and plates blurred) before they are stored,
so this endpoint only serves files the redactor wrote.
"""

#Third-party imports
from fastapi import APIRouter, Depends, Query, Request, Response
from sqlalchemy.orm import Session as DbSession

#Other files imports
from src.api_endpoints.routers.shared import ERROR_RESPONSES, binary_response
from src.models.id_types import RunId
from src.resources.db.session import get_db
from src.services import frames_service
from src.utils.limiter import limiter as SlowLimiter
from src.utils.route_config import limit_for, resource_cfg, route_path

"""API ROUTER-----------------------------------------------------------"""
cfg = resource_cfg("frames")
router = APIRouter(prefix=cfg["endpoint_prefix"], tags=[cfg["endpoint_tag"]], responses=ERROR_RESPONSES)


@router.get(route_path("frames", "get"), response_class=Response,
            responses=binary_response("image/jpeg", "A redacted sampled frame"))
@SlowLimiter.limit(limit_for("frames", "get"))
def get_frame(
    request: Request, run_id: RunId, frame_number: int,
    annotated: bool = Query(default=False), track_id: int | None = Query(default=None, ge=0),
    db: DbSession = Depends(get_db),
) -> Response:
    """A stored sampled frame of the run (faces and plates already pixelated)."""
    #Annotated frames need detections and arrive with the detector (Phase 3); until then the plain frame is returned.
    _ = (annotated, track_id)
    return Response(content=frames_service.get_run_frame(db, run_id, frame_number), media_type="image/jpeg")
