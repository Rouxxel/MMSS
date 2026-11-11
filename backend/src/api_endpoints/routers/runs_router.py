"""
#############################################################################
### Runs router
###
### @file runs_router.py
### @author Sebastian Russo
### @date 2026
#############################################################################

Start and cancel analysis runs, list runs, and read run status. Stub data until
B2.5.
"""

#Third-party imports
from fastapi import APIRouter, Depends, Query, Request, Response
from sqlalchemy.orm import Session as DbSession

#Other files imports
from src.api_endpoints.routers.shared import ERROR_RESPONSES
from src.models.id_types import RunId, SessionId
from src.models.run import AnalysisRun, AnalyzeRequest, RunList, RunStatusResponse
from src.resources.db.session import get_db
from src.models.run_compare import RunComparison
from src.services import compare_service, runs_service
from src.utils.limiter import limiter as SlowLimiter
from src.utils.route_config import limit_for, resource_cfg, route_path

"""API ROUTER-----------------------------------------------------------"""
cfg = resource_cfg("runs")
router = APIRouter(prefix=cfg["endpoint_prefix"], tags=[cfg["endpoint_tag"]], responses=ERROR_RESPONSES)


@router.post(route_path("runs", "analyze"), response_model=AnalysisRun, status_code=202)
@SlowLimiter.limit(limit_for("runs", "analyze"))
def start_analysis(
    request: Request, response: Response, session_id: SessionId, body: AnalyzeRequest | None = None,
    db: DbSession = Depends(get_db),
) -> AnalysisRun:
    """Start a new analysis run. Returns 202 and a Location header to the status endpoint."""
    run = runs_service.start_run(db, session_id, body)
    response.headers["Location"] = f"/api/sessions/{session_id}/status?run_id={run.run_id}"
    return run


@router.post(route_path("runs", "cancel"), response_model=AnalysisRun, status_code=202)
@SlowLimiter.limit(limit_for("runs", "cancel"))
def cancel_run(request: Request, run_id: RunId, db: DbSession = Depends(get_db)) -> AnalysisRun:
    """Cancel an active run. Events produced so far are kept."""
    return runs_service.cancel_run(db, run_id)


@router.get(route_path("runs", "compare"), response_model=RunComparison)
@SlowLimiter.limit(limit_for("runs", "compare"))
def compare_runs(
    request: Request, session_id: SessionId, base_run_id: RunId | None = Query(default=None),
    other_run_id: RunId | None = Query(default=None), db: DbSession = Depends(get_db),
) -> RunComparison:
    """Compare two runs of a session: configuration differences, event counts and matched incidents.
    Without parameters it compares the latest run with the run before it."""
    return compare_service.compare_runs(db, session_id, base_run_id, other_run_id)


@router.get(route_path("runs", "list"), response_model=RunList)
@SlowLimiter.limit(limit_for("runs", "list"))
def list_runs(request: Request, session_id: SessionId, db: DbSession = Depends(get_db)) -> RunList:
    """List runs of a session, newest first."""
    return runs_service.list_runs(db, session_id)


@router.get(route_path("runs", "status"), response_model=RunStatusResponse)
@SlowLimiter.limit(limit_for("runs", "status"))
def get_run_status(
    request: Request, session_id: SessionId, run_id: RunId | None = Query(default=None),
    db: DbSession = Depends(get_db),
) -> RunStatusResponse:
    """Status and progress of the latest run (or the given one)."""
    return runs_service.run_status(db, session_id, run_id)
