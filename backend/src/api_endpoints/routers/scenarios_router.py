"""
#############################################################################
### Scenarios router
###
### @file scenarios_router.py
### @author Sebastian Russo
### @date 2026
#############################################################################

``GET /api/scenarios``: predefined zone presets (fallback for the zone editor). Stub
data until B1.8, which reads ``scenarios/*.json``.
"""

#Third-party imports
from fastapi import APIRouter, Request

#Other files imports
from src.models.system import ScenarioList
from src.services import contract_stubs
from src.utils.limiter import limiter as SlowLimiter
from src.utils.route_config import limit_for, resource_cfg, route_path

"""API ROUTER-----------------------------------------------------------"""
cfg = resource_cfg("scenarios")
router = APIRouter(prefix=cfg["endpoint_prefix"], tags=[cfg["endpoint_tag"]])


@router.get(route_path("scenarios", "list"), response_model=ScenarioList)
@SlowLimiter.limit(limit_for("scenarios", "list"))
def list_scenarios(request: Request) -> ScenarioList:
    """List scenario presets."""
    return ScenarioList(items=contract_stubs.scenarios())
