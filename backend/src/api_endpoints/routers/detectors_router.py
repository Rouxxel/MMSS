"""
#############################################################################
### Detectors router
###
### @file detectors_router.py
### @author Sebastian Russo
### @date 2026
#############################################################################

``GET /api/detectors``: the detector bank with availability, so the UI can show
which classes are active. Stub data until the detector bank exists (B3.3).
"""

#Third-party imports
from fastapi import APIRouter, Request

#Other files imports
from src.models.system import DetectorList
from src.services import detectors_service
from src.utils.limiter import limiter as SlowLimiter
from src.utils.route_config import limit_for, resource_cfg, route_path

"""API ROUTER-----------------------------------------------------------"""
cfg = resource_cfg("detectors")
router = APIRouter(prefix=cfg["endpoint_prefix"], tags=[cfg["endpoint_tag"]])


@router.get(route_path("detectors", "list"), response_model=DetectorList)
@SlowLimiter.limit(limit_for("detectors", "list"))
def list_detectors(request: Request) -> DetectorList:
    """List detector adapters and their availability."""
    return DetectorList(items=detectors_service.list_detectors())
