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
from fastapi import APIRouter, Query, Request

#Other files imports
from src.api_endpoints.routers.shared import ERROR_RESPONSES
from src.models.enums import EventType, ObjectGroup, RunStatus
from src.models.event import EventList
from src.models.id_types import RunId, SessionId, ZoneId
from src.services import contract_stubs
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
) -> EventList:
    """Events with `sequence > after_sequence`, ordered by sequence."""
    items = [
        e for e in contract_stubs.events()
        if e.sequence > after_sequence
        and (event_type is None or e.event_type == event_type)
        and (object_group is None or e.object_type == object_group)
        and (track_id is None or e.track_id == track_id)
        and (zone_id is None or e.zone_id == zone_id)
    ][:limit]
    last = max((e.sequence for e in items), default=after_sequence)
    return EventList(items=items, last_sequence=last, run_status=RunStatus.PROCESSING)
