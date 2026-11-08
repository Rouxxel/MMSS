"""
#############################################################################
### Live router
###
### @file live_router.py
### @author Sebastian Russo
### @date 2026
#############################################################################

Start and stop a live run on a session and read its status and latest redacted
frame. Stub data until B6.
"""

#Third-party imports
from fastapi import APIRouter, Request, Response

#Other files imports
from src.api_endpoints.routers.shared import ERROR_RESPONSES, binary_response
from src.models.id_types import SessionId
from src.models.run import AnalysisRun
from src.models.system import LiveStatus
from src.services import contract_stubs
from src.utils.limiter import limiter as SlowLimiter
from src.utils.route_config import limit_for, resource_cfg, route_path

"""API ROUTER-----------------------------------------------------------"""
cfg = resource_cfg("live")
router = APIRouter(prefix=cfg["endpoint_prefix"], tags=[cfg["endpoint_tag"]], responses=ERROR_RESPONSES)


@router.post(route_path("live", "start"), response_model=AnalysisRun, status_code=202)
@SlowLimiter.limit(limit_for("live", "start"))
def start_live(request: Request, session_id: SessionId) -> AnalysisRun:
    """Start a live run."""
    return contract_stubs.run()


@router.post(route_path("live", "stop"), response_model=AnalysisRun, status_code=202)
@SlowLimiter.limit(limit_for("live", "stop"))
def stop_live(request: Request, session_id: SessionId) -> AnalysisRun:
    """Stop the live run."""
    return contract_stubs.run()


@router.get(route_path("live", "frame"), response_class=Response,
            responses=binary_response("image/jpeg", "Latest redacted live frame"))
@SlowLimiter.limit(limit_for("live", "frame"))
def get_live_frame(request: Request, session_id: SessionId) -> Response:
    """Latest redacted frame with overlay metadata in headers."""
    #PHASE 0 PLACEHOLDER: flat gray image. B6 replaces this with a RedactedFrame from the live store.
    return Response(
        content=contract_stubs.TINY_JPEG,
        media_type="image/jpeg",
        headers={
            "X-Frame-Number": "0",
            "X-Captured-At": "2026-11-10T10:00:00Z",
            "X-Video-Timestamp": "0.0",
            "Cache-Control": "no-store",
        },
    )


@router.get(route_path("live", "status"), response_model=LiveStatus)
@SlowLimiter.limit(limit_for("live", "status"))
def get_live_status(request: Request, session_id: SessionId) -> LiveStatus:
    """Live run health and counters."""
    return contract_stubs.live_status()
