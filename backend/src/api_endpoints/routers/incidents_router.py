"""
#############################################################################
### Incidents router
###
### @file incidents_router.py
### @author Sebastian Russo
### @date 2026
#############################################################################

The Incident Center list, the incidents of one session, and the incident detail.
Stub data until B3.10 and B4.6.
"""

#Third-party imports
from fastapi import APIRouter, Depends, Query, Request
from sqlalchemy.orm import Session as DbSession

#Other files imports
from src.api_endpoints.routers.shared import ERROR_RESPONSES
from src.models.enums import IncidentStatus, ReviewPriority
from src.models.id_types import IncidentId, RunId, SessionId
from src.models.incident import IncidentDetail, IncidentList
from src.resources.db.session import get_db
from src.services import results_service
from src.utils.limiter import limiter as SlowLimiter
from src.utils.route_config import limit_for, resource_cfg, route_path

"""API ROUTER-----------------------------------------------------------"""
cfg = resource_cfg("incidents")
router = APIRouter(prefix=cfg["endpoint_prefix"], tags=[cfg["endpoint_tag"]], responses=ERROR_RESPONSES)


@router.get(route_path("incidents", "list_all"), response_model=IncidentList)
@SlowLimiter.limit(limit_for("incidents", "list_all"))
def list_incidents(
    request: Request,
    status: IncidentStatus | None = Query(default=None),
    priority: ReviewPriority | None = Query(default=None),
    session_id: SessionId | None = Query(default=None),
    limit: int = Query(default=50, ge=1, le=200),
    cursor: str | None = Query(default=None),
    db: DbSession = Depends(get_db),
) -> IncidentList:
    """Incident Center list across sessions."""
    return results_service.list_incidents(
        db, status.value if status else None, priority.value if priority else None, session_id, limit, cursor,
    )


@router.get(route_path("incidents", "for_session"), response_model=IncidentList)
@SlowLimiter.limit(limit_for("incidents", "for_session"))
def list_session_incidents(
    request: Request, session_id: SessionId, run_id: RunId | None = Query(default=None),
    db: DbSession = Depends(get_db),
) -> IncidentList:
    """Incidents of one session (latest run, or the given one)."""
    return results_service.list_session_incidents(db, session_id, run_id)


@router.get(route_path("incidents", "get_one"), response_model=IncidentDetail)
@SlowLimiter.limit(limit_for("incidents", "get_one"))
def get_incident(request: Request, incident_id: IncidentId, db: DbSession = Depends(get_db)) -> IncidentDetail:
    """Incident detail with events, findings, verifications, alerts, and reviews."""
    return results_service.get_incident(db, incident_id)
