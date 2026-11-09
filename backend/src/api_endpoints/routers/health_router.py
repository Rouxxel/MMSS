"""
#############################################################################
### Health router
###
### @file health_router.py
### @author Sebastian Russo
### @date 2026
#############################################################################

``GET /api/health``: liveness and dependency status. Returns 200 when the database
answers and 503 when it does not. The worker heartbeat is reported once the
worker exists (Phase 2).
"""

#Third-party imports
from fastapi import APIRouter, Depends, Request
from fastapi.responses import JSONResponse
from sqlalchemy import text
from sqlalchemy.orm import Session

#Other files imports
from src.core_specs.configuration.settings import get_settings
from src.models.system import HealthResponse
from src.redaction import factory as redaction_factory
from src.resources.db.session import get_db
from src.utils.custom_logger import log_handler
from src.utils.limiter import limiter as SlowLimiter
from src.utils.route_config import limit_for, resource_cfg, route_path

"""API ROUTER-----------------------------------------------------------"""
cfg = resource_cfg("health")
router = APIRouter(prefix=cfg["endpoint_prefix"], tags=[cfg["endpoint_tag"]])


@router.get(route_path("health", "get"), response_model=HealthResponse,
            responses={503: {"model": HealthResponse, "description": "Database unreachable"}})
@SlowLimiter.limit(limit_for("health", "get"))
def get_health(request: Request, db: Session = Depends(get_db)):
    """Check that the API is up and the database answers."""
    settings = get_settings()
    db_ok = True
    try:
        db.execute(text("SELECT 1"))
    except Exception as exc:  # pylint: disable=broad-exception-caught
        db_ok = False
        log_handler.error(f"Health check: database unreachable ({type(exc).__name__})")
    body = HealthResponse(
        status="ok" if db_ok else "degraded",
        db="ok" if db_ok else "error",
        worker_heartbeat_age_seconds=None,
        live_enabled=settings.live_ready,
        redaction_ready=redaction_factory.face_model_available(),
    )
    if db_ok:
        return body
    return JSONResponse(status_code=503, content=body.model_dump(mode="json"))
