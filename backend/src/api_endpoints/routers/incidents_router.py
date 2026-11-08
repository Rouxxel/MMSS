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
from fastapi import APIRouter, Query, Request

#Other files imports
from src.api_endpoints.routers.shared import ERROR_RESPONSES
from src.models.enums import IncidentStatus, ReviewPriority
from src.models.id_types import IncidentId, RunId, SessionId
from src.models.incident import IncidentDetail, IncidentList
from src.services import contract_stubs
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
) -> IncidentList:
    """Incident Center list across sessions."""
    items = [
        i for i in contract_stubs.incident_summaries()
        if (status is None or i.status == status) and (priority is None or i.review_priority == priority)
        and (session_id is None or i.session_id == session_id)
    ]
    return IncidentList(items=items[:limit])


@router.get(route_path("incidents", "for_session"), response_model=IncidentList)
@SlowLimiter.limit(limit_for("incidents", "for_session"))
def list_session_incidents(
    request: Request, session_id: SessionId, run_id: RunId | None = Query(default=None),
) -> IncidentList:
    """Incidents of one session (latest run, or the given one)."""
    return IncidentList(items=contract_stubs.incident_summaries())


@router.get(route_path("incidents", "get_one"), response_model=IncidentDetail)
@SlowLimiter.limit(limit_for("incidents", "get_one"))
def get_incident(request: Request, incident_id: IncidentId) -> IncidentDetail:
    """Incident detail with events, findings, verifications, alerts, and reviews."""
    return IncidentDetail(
        incident=contract_stubs.incident(), events=contract_stubs.events()[1:4],
        findings=contract_stubs.findings(), verifications=[], alerts=[],
        reviews=[contract_stubs.review()], report_available=True,
    )
