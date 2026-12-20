"""
#############################################################################
### Main backend file
###
### @file main.py
### @author Sebastian Russo
### @date 2026
#############################################################################

Creates the MMSS FastAPI app: routers, problem+json error handlers, rate limiter
and startup checks. Run locally with `python main.py` (binds to 127.0.0.1 by default).
"""

#Native imports
from contextlib import asynccontextmanager
from pathlib import Path

#Third-party imports
import uvicorn
from dotenv import load_dotenv
from fastapi import Depends, FastAPI
from fastapi.middleware.cors import CORSMiddleware
from fastapi.routing import APIRoute
load_dotenv()

#Other files imports
from src.auth.gate import access_gate
from src.core_specs.configuration.config_loader import config_loader
from src.core_specs.configuration.settings import get_settings
from src.utils import log_context
from src.utils.custom_logger import log_handler
from src.utils.limiter import limiter
from src.utils.problem_details import register_exception_handlers
from src.utils.secure_file_io import set_allowed_root

#Endpoints imports
from src.api_endpoints.routers.alerts_router import router as alerts_router
from src.api_endpoints.routers.auth_router import router as auth_router
from src.api_endpoints.routers.detections_router import router as detections_router
from src.api_endpoints.routers.detectors_router import router as detectors_router
from src.api_endpoints.routers.events_router import router as events_router
from src.api_endpoints.routers.frames_router import router as frames_router
from src.api_endpoints.routers.health_router import router as health_router
from src.api_endpoints.routers.incidents_router import router as incidents_router
from src.api_endpoints.routers.live_router import router as live_router
from src.api_endpoints.routers.reports_router import router as reports_router
from src.api_endpoints.routers.reviews_router import router as reviews_router
from src.api_endpoints.routers.runs_router import router as runs_router
from src.api_endpoints.routers.scenarios_router import router as scenarios_router
from src.api_endpoints.routers.sessions_router import router as sessions_router
from src.api_endpoints.routers.sources_router import router as sources_router
from src.api_endpoints.routers.stats_router import router as stats_router
from src.api_endpoints.routers.system_router import router as system_router
from src.api_endpoints.routers.video_router import router as video_router
from src.api_endpoints.routers.zones_router import router as zones_router

"""API APP-----------------------------------------------------------"""
@asynccontextmanager
async def lifespan(_app: FastAPI):
    """Startup checks and shutdown logging."""
    settings = get_settings()
    data_dir = Path(settings.data_dir)
    data_dir.mkdir(parents=True, exist_ok=True)
    set_allowed_root(str(data_dir))
    if not settings.is_loopback_host:
        log_handler.warning(
            "HOST is not a loopback address. MMSS has no authentication by default; "
            "do not expose it to a network you do not trust."
        )
    log_handler.info(f"MMSS API starting on {settings.host}:{settings.server_port}")
    yield
    log_handler.info("MMSS API shutting down")


def _route_name_as_id(route: APIRoute) -> str:
    """Use the function name as operationId so generated client names stay stable."""
    return route.name


def add_cors(target: FastAPI, origins: list[str]) -> None:
    """
    Allow direct browser calls from ``origins`` (fallback to the Next.js proxy).

    No middleware is added when ``origins`` is empty. Credentials are allowed for the
    access-gate cookie, so a wildcard origin is never used. Range headers are allowed and
    exposed so the browser can seek in served videos.
    """
    if not origins:
        return
    target.add_middleware(
        CORSMiddleware,
        allow_origins=origins,
        allow_credentials=True,
        allow_methods=["GET", "POST", "PUT", "PATCH", "DELETE"],
        allow_headers=["Range", "Content-Type"],
        expose_headers=["Content-Range", "Accept-Ranges"],
    )


app = FastAPI(
    lifespan=lifespan,
    title="MMSS API",
    version="0.2.0",
    description="Multi Model Security System. Decision support for human operators.",
    openapi_url="/api/openapi.json",
    docs_url="/api/docs",
    redoc_url=None,
    generate_unique_id_function=_route_name_as_id,
    dependencies=[Depends(access_gate)],  #No-op unless MMSS_ACCESS_TOKEN is set
)

@app.middleware("http")
async def bind_log_ids(request, call_next):
    """Attach session_id / run_id / incident_id found in the path to this request's log lines."""
    token = log_context.set_ids(**log_context.ids_from_path(request.url.path))
    try:
        return await call_next(request)
    finally:
        log_context.reset_ids(token)


app.state.limiter = limiter
register_exception_handlers(app)
add_cors(app, get_settings().cors_origin_list)

"""ROUTERS-----------------------------------------------------------"""
for _router in (
    health_router, system_router, stats_router, scenarios_router, detectors_router,
    sessions_router, video_router, zones_router, runs_router, detections_router,
    events_router, incidents_router, reviews_router, reports_router, frames_router,
    sources_router, live_router, alerts_router, auth_router,
):
    app.include_router(_router)

"""START SERVER-----------------------------------------------------------"""
if __name__ == "__main__":
    _settings = get_settings()
    _network = config_loader["network"]
    uvicorn.run(
        _network["uvicorn_app_reference"],
        host=_settings.host,
        port=_settings.server_port,
        reload=_settings.reload,
        workers=_settings.workers,
        proxy_headers=_network["proxy_headers"],
    )
