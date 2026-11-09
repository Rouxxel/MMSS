"""
#############################################################################
### Events router
###
### @file events_router.py
### @author Sebastian Russo
### @date 2026
#############################################################################

Incremental event feed. Clients poll with ``after_sequence`` and keep the highest
sequence they have seen. The stub filters sample events the same way the real
service will (B3.9).
"""

#Third-party imports
from fastapi import APIRouter, Depends, Query, Request
from sqlalchemy.orm import Session as DbSession

#Other files imports
from src.api_endpoints.routers.shared import ERROR_RESPONSES
from src.models.enums import EventType, ObjectGroup
from src.models.event import EventList
from src.models.id_types import RunId, SessionId, ZoneId
from src.resources.db.session import get_db
from src.services import results_service
from src.utils.limiter import limiter as SlowLimiter
from src.utils.route_config import limit_for, resource_cfg, route_path

"""API ROUTER-----------------------------------------------------------"""
cfg = resource_cfg("events")
router = APIRouter(prefix=cfg["endpoint_prefix"], tags=[cfg["endpoint_tag"]], responses=ERROR_RESPONSES)


@router.get(route_path("events", "list"), response_model=EventList)
@SlowLimiter.limit(limit_for("events", "list"))
def list_events(
    request: Request,
    session_id: SessionId,
    run_id: RunId | None = Query(default=None),
    after_sequence: int = Query(default=0, ge=0),
    event_type: EventType | None = Query(default=None),
    object_group: ObjectGroup | None = Query(default=None),
    track_id: int | None = Query(default=None, ge=0),
    zone_id: ZoneId | None = Query(default=None),
    limit: int = Query(default=200, ge=1, le=200),
    db: DbSession = Depends(get_db),
) -> EventList:
    """Events with `sequence > after_sequence`, ordered by sequence."""
    return results_service.list_events(
        db, session_id, run_id, after_sequence, limit, event_type, object_group, track_id, zone_id,
    )
