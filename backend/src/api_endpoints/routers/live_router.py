"""
#############################################################################
### Live router
###
### @file live_router.py
### @author Sebastian Russo
### @date 2026
#############################################################################

Start and stop a live run, read its status and fetch the latest REDACTED frame. The browser
never receives the raw stream. Every route needs live mode to be enabled (`require_live`).
"""

#Third-party imports
from fastapi import APIRouter, Depends, Query, Request, Response
from sqlalchemy.orm import Session as DbSession

#Other files imports
from src.api_endpoints.routers.shared import ERROR_RESPONSES, binary_response
from src.auth.gate import require_live
from src.models.id_types import SessionId
from src.models.run import AnalysisRun
from src.models.system import LiveStatus
from src.resources.db.session import get_db
from src.services import live_service
from src.utils.limiter import limiter as SlowLimiter
from src.utils.route_config import limit_for, resource_cfg, route_path

"""API ROUTER-----------------------------------------------------------"""
cfg = resource_cfg("live")
router = APIRouter(prefix=cfg["endpoint_prefix"], tags=[cfg["endpoint_tag"]], responses=ERROR_RESPONSES,
                   dependencies=[Depends(require_live)])


@router.post(route_path("live", "start"), response_model=AnalysisRun, status_code=202)
@SlowLimiter.limit(limit_for("live", "start"))
def start_live(request: Request, session_id: SessionId, db: DbSession = Depends(get_db)) -> AnalysisRun:
    """Start a live run."""
    return live_service.start_live(db, session_id)


@router.post(route_path("live", "stop"), response_model=AnalysisRun, status_code=202)
@SlowLimiter.limit(limit_for("live", "stop"))
def stop_live(request: Request, session_id: SessionId, db: DbSession = Depends(get_db)) -> AnalysisRun:
    """Stop the live run. Open incidents are closed and investigated."""
    return live_service.stop_live(db, session_id)


@router.get(route_path("live", "frame"), response_class=Response,
            responses=binary_response("image/jpeg", "Latest redacted live frame"))
@SlowLimiter.limit(limit_for("live", "frame"))
def get_live_frame(request: Request, session_id: SessionId, annotate: bool = Query(default=True),
                   db: DbSession = Depends(get_db)) -> Response:
    """Latest redacted frame, with boxes, labels and the zone drawn on it when ``annotate`` is true."""
    data, row = live_service.get_frame(db, session_id, annotate)
    return Response(
        content=data, media_type="image/jpeg",
        headers={
            "X-Frame-Number": str(row.frame_number),
            "X-Captured-At": row.captured_at.isoformat() if row.captured_at else "",
            "X-Video-Timestamp": str(row.video_timestamp_seconds),
            "Cache-Control": "no-store",
        },
    )


@router.get(route_path("live", "status"), response_model=LiveStatus)
@SlowLimiter.limit(limit_for("live", "status"))
def get_live_status(request: Request, session_id: SessionId, db: DbSession = Depends(get_db)) -> LiveStatus:
    """Live run health and counters."""
    return live_service.get_status(db, session_id)
