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
from fastapi import APIRouter, Depends, Query, Request, Response
from sqlalchemy.orm import Session as DbSession

#Other files imports
from src.api_endpoints.routers.shared import ERROR_RESPONSES
from src.models.id_types import SessionId
from src.models.session import Session, SessionCreate, SessionDetail, SessionList
from src.resources.db.session import get_db
from src.services import sessions_service
from src.utils.limiter import limiter as SlowLimiter
from src.utils.route_config import limit_for, resource_cfg, route_path

"""API ROUTER-----------------------------------------------------------"""
cfg = resource_cfg("sessions")
router = APIRouter(prefix=cfg["endpoint_prefix"], tags=[cfg["endpoint_tag"]], responses=ERROR_RESPONSES)


@router.post(route_path("sessions", "create"), response_model=Session, status_code=201)
@SlowLimiter.limit(limit_for("sessions", "create"))
def create_session(request: Request, body: SessionCreate, db: DbSession = Depends(get_db)) -> Session:
    """Create a simulation session."""
    return sessions_service.create_session(db, body)


@router.get(route_path("sessions", "list"), response_model=SessionList)
@SlowLimiter.limit(limit_for("sessions", "list"))
def list_sessions(
    request: Request,
    status: str | None = Query(default=None, description="Filter by session status"),
    limit: int = Query(default=50, ge=1, le=200),
    cursor: str | None = Query(default=None),
    db: DbSession = Depends(get_db),
) -> SessionList:
    """List sessions with incident counts."""
    return sessions_service.list_sessions(db, status, limit, cursor)


@router.get(route_path("sessions", "get_one"), response_model=SessionDetail)
@SlowLimiter.limit(limit_for("sessions", "get_one"))
def get_session(request: Request, session_id: SessionId, db: DbSession = Depends(get_db)) -> SessionDetail:
    """Session details with video metadata, zones, and the latest run."""
    return sessions_service.get_detail(db, session_id)


@router.delete(route_path("sessions", "delete"), status_code=204, response_class=Response)
@SlowLimiter.limit(limit_for("sessions", "delete"))
def delete_session(request: Request, session_id: SessionId, db: DbSession = Depends(get_db)) -> Response:
    """Delete a session and all its data."""
    sessions_service.delete_session(db, session_id)
    return Response(status_code=204)
