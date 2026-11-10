"""
#############################################################################
### Sources router
###
### @file sources_router.py
### @author Sebastian Russo
### @date 2026
#############################################################################

Camera sources the operator owns or is authorized to use. Every route needs live mode to be
enabled (`require_live`). URLs are never returned in clear text; only a masked form.
"""

#Third-party imports
from fastapi import APIRouter, Depends, Request
from sqlalchemy.orm import Session as DbSession

#Other files imports
from src.api_endpoints.routers.shared import ERROR_RESPONSES
from src.auth.gate import require_live
from src.models.id_types import SourceId
from src.models.source import Source, SourceCreate, SourceList, SourceTestResponse
from src.resources.db.session import get_db
from src.services import sources_service
from src.utils.limiter import limiter as SlowLimiter
from src.utils.route_config import limit_for, resource_cfg, route_path

"""API ROUTER-----------------------------------------------------------"""
cfg = resource_cfg("sources")
router = APIRouter(prefix=cfg["endpoint_prefix"], tags=[cfg["endpoint_tag"]], responses=ERROR_RESPONSES,
                   dependencies=[Depends(require_live)])


@router.post(route_path("sources", "create"), response_model=Source, status_code=201)
@SlowLimiter.limit(limit_for("sources", "create"))
def create_source(request: Request, body: SourceCreate, db: DbSession = Depends(get_db)) -> Source:
    """Add a camera source. Requires the authorization confirmation."""
    return sources_service.create_source(db, body)


@router.get(route_path("sources", "list"), response_model=SourceList)
@SlowLimiter.limit(limit_for("sources", "list"))
def list_sources(request: Request, db: DbSession = Depends(get_db)) -> SourceList:
    """List camera sources."""
    return sources_service.list_sources(db)


@router.get(route_path("sources", "get_one"), response_model=Source)
@SlowLimiter.limit(limit_for("sources", "get_one"))
def get_source(request: Request, source_id: SourceId, db: DbSession = Depends(get_db)) -> Source:
    """One camera source."""
    return sources_service.to_source(sources_service.require_source(db, source_id), db)


@router.delete(route_path("sources", "delete"), status_code=204)
@SlowLimiter.limit(limit_for("sources", "delete"))
def delete_source(request: Request, source_id: SourceId, db: DbSession = Depends(get_db)) -> None:
    """Delete a camera source that no session uses."""
    sources_service.delete_source(db, source_id)


@router.post(route_path("sources", "test"), response_model=SourceTestResponse)
@SlowLimiter.limit(limit_for("sources", "test"))
def test_source(request: Request, source_id: SourceId, db: DbSession = Depends(get_db)) -> SourceTestResponse:
    """Try to connect and return one redacted preview frame."""
    return sources_service.test_source(db, source_id)
