"""
#############################################################################
### Sessions router
###
### @file sessions_router.py
### @author Sebastian Russo
### @date 2026
#############################################################################

Create, list, read, and delete simulation sessions. Stub data until B1.1.
"""

#Third-party imports
from fastapi import APIRouter, Query, Request, Response

#Other files imports
from src.api_endpoints.routers.shared import ERROR_RESPONSES
from src.models.id_types import SessionId
from src.models.session import Session, SessionCreate, SessionDetail, SessionList
from src.services import contract_stubs
from src.utils.limiter import limiter as SlowLimiter
from src.utils.route_config import limit_for, resource_cfg, route_path

"""API ROUTER-----------------------------------------------------------"""
cfg = resource_cfg("sessions")
router = APIRouter(prefix=cfg["endpoint_prefix"], tags=[cfg["endpoint_tag"]], responses=ERROR_RESPONSES)


@router.post(route_path("sessions", "create"), response_model=Session, status_code=201)
@SlowLimiter.limit(limit_for("sessions", "create"))
def create_session(request: Request, body: SessionCreate) -> Session:
    """Create a simulation session."""
    return contract_stubs.session()


@router.get(route_path("sessions", "list"), response_model=SessionList)
@SlowLimiter.limit(limit_for("sessions", "list"))
def list_sessions(
    request: Request,
    status: str | None = Query(default=None, description="Filter by session status"),
    limit: int = Query(default=50, ge=1, le=200),
    cursor: str | None = Query(default=None),
) -> SessionList:
    """List sessions with incident counts."""
    return SessionList(items=[contract_stubs.session_summary()])


@router.get(route_path("sessions", "get_one"), response_model=SessionDetail)
@SlowLimiter.limit(limit_for("sessions", "get_one"))
def get_session(request: Request, session_id: SessionId) -> SessionDetail:
    """Session details with video metadata, zones, and the latest run."""
    return SessionDetail(
        session=contract_stubs.session(), video=contract_stubs.video(),
        zones=[contract_stubs.zone()], latest_run=contract_stubs.run(),
    )


@router.delete(route_path("sessions", "delete"), status_code=204, response_class=Response)
@SlowLimiter.limit(limit_for("sessions", "delete"))
def delete_session(request: Request, session_id: SessionId) -> Response:
    """Delete a session and all its data."""
    return Response(status_code=204)
