"""
#############################################################################
### Zones router
###
### @file zones_router.py
### @author Sebastian Russo
### @date 2026
#############################################################################

Read and replace the zones of a session. Stub data until B1.6.
"""

#Third-party imports
from fastapi import APIRouter, Depends, Request
from sqlalchemy.orm import Session as DbSession

#Other files imports
from src.api_endpoints.routers.shared import ERROR_RESPONSES
from src.models.id_types import SessionId
from src.models.zone import ZonesPut, ZonesResponse
from src.resources.db.session import get_db
from src.services import zones_service
from src.utils.limiter import limiter as SlowLimiter
from src.utils.route_config import limit_for, resource_cfg, route_path

"""API ROUTER-----------------------------------------------------------"""
cfg = resource_cfg("zones")
router = APIRouter(prefix=cfg["endpoint_prefix"], tags=[cfg["endpoint_tag"]], responses=ERROR_RESPONSES)


@router.get(route_path("zones", "get"), response_model=ZonesResponse)
@SlowLimiter.limit(limit_for("zones", "get"))
def get_zones(request: Request, session_id: SessionId, db: DbSession = Depends(get_db)) -> ZonesResponse:
    """Zones and rules of a session."""
    return zones_service.get_zones(db, session_id)


@router.put(route_path("zones", "put"), response_model=ZonesResponse)
@SlowLimiter.limit(limit_for("zones", "put"))
def put_zones(
    request: Request, session_id: SessionId, body: ZonesPut, db: DbSession = Depends(get_db),
) -> ZonesResponse:
    """Replace all zones of a session."""
    return zones_service.put_zones(db, session_id, body.zones)
