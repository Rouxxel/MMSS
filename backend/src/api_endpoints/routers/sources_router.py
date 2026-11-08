"""
#############################################################################
### Sources router
###
### @file sources_router.py
### @author Sebastian Russo
### @date 2026
#############################################################################

Camera sources the operator owns or is authorized to use. Stub data until B6.
URLs are never returned in clear text; only a masked form.
"""

#Third-party imports
from fastapi import APIRouter, Request

#Other files imports
from src.api_endpoints.routers.shared import ERROR_RESPONSES
from src.models.enums import SourceStatus
from src.models.id_types import SourceId
from src.models.source import Source, SourceCreate, SourceList, SourceTestResponse
from src.services import contract_stubs
from src.utils.limiter import limiter as SlowLimiter
from src.utils.route_config import limit_for, resource_cfg, route_path

"""API ROUTER-----------------------------------------------------------"""
cfg = resource_cfg("sources")
router = APIRouter(prefix=cfg["endpoint_prefix"], tags=[cfg["endpoint_tag"]], responses=ERROR_RESPONSES)


@router.post(route_path("sources", "create"), response_model=Source, status_code=201)
@SlowLimiter.limit(limit_for("sources", "create"))
def create_source(request: Request, body: SourceCreate) -> Source:
    """Add a camera source. Requires the authorization confirmation."""
    return contract_stubs.source()


@router.get(route_path("sources", "list"), response_model=SourceList)
@SlowLimiter.limit(limit_for("sources", "list"))
def list_sources(request: Request) -> SourceList:
    """List camera sources."""
    return SourceList(items=[contract_stubs.source()])


@router.get(route_path("sources", "get_one"), response_model=Source)
@SlowLimiter.limit(limit_for("sources", "get_one"))
def get_source(request: Request, source_id: SourceId) -> Source:
    """One camera source."""
    return contract_stubs.source()


@router.delete(route_path("sources", "delete"), status_code=204)
@SlowLimiter.limit(limit_for("sources", "delete"))
def delete_source(request: Request, source_id: SourceId) -> None:
    """Delete a camera source."""
    return None


@router.post(route_path("sources", "test"), response_model=SourceTestResponse)
@SlowLimiter.limit(limit_for("sources", "test"))
def test_source(request: Request, source_id: SourceId) -> SourceTestResponse:
    """Try to connect and return a redacted preview frame."""
    return SourceTestResponse(status=SourceStatus.ONLINE, preview_jpeg_base64=None)
