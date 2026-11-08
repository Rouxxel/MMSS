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
from fastapi import APIRouter, Depends, Request
from sqlalchemy.orm import Session as DbSession

#Other files imports
from src.models.system import Stats
from src.resources.db.session import get_db
from src.services import stats_service
from src.utils.limiter import limiter as SlowLimiter
from src.utils.route_config import limit_for, resource_cfg, route_path

"""API ROUTER-----------------------------------------------------------"""
cfg = resource_cfg("stats")
router = APIRouter(prefix=cfg["endpoint_prefix"], tags=[cfg["endpoint_tag"]])


@router.get(route_path("stats", "get"), response_model=Stats)
@SlowLimiter.limit(limit_for("stats", "get"))
def get_stats(request: Request, db: DbSession = Depends(get_db)) -> Stats:
    """Return dashboard totals."""
    return stats_service.get_stats(db)
