"""
#############################################################################
### Stats router
###
### @file stats_router.py
### @author Sebastian Russo
### @date 2026
#############################################################################

``GET /api/stats``: totals for the Overview dashboard. Stub data until B1.2.
"""

#Third-party imports
from fastapi import APIRouter, Request

#Other files imports
from src.models.system import Stats
from src.services import contract_stubs
from src.utils.limiter import limiter as SlowLimiter
from src.utils.route_config import limit_for, resource_cfg, route_path

"""API ROUTER-----------------------------------------------------------"""
cfg = resource_cfg("stats")
router = APIRouter(prefix=cfg["endpoint_prefix"], tags=[cfg["endpoint_tag"]])


@router.get(route_path("stats", "get"), response_model=Stats)
@SlowLimiter.limit(limit_for("stats", "get"))
def get_stats(request: Request) -> Stats:
    """Return dashboard totals."""
    return contract_stubs.stats()
