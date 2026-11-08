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
from fastapi import APIRouter, Query, Request, Response

#Other files imports
from src.api_endpoints.routers.shared import ERROR_RESPONSES
from src.models.id_types import RunId, SessionId
from src.models.run import AnalysisRun, AnalyzeRequest, RunList, RunStatusResponse
from src.services import contract_stubs
from src.utils.limiter import limiter as SlowLimiter
from src.utils.route_config import limit_for, resource_cfg, route_path

"""API ROUTER-----------------------------------------------------------"""
cfg = resource_cfg("runs")
router = APIRouter(prefix=cfg["endpoint_prefix"], tags=[cfg["endpoint_tag"]], responses=ERROR_RESPONSES)


@router.post(route_path("runs", "analyze"), response_model=AnalysisRun, status_code=202)
@SlowLimiter.limit(limit_for("runs", "analyze"))
def start_analysis(
    request: Request, response: Response, session_id: SessionId, body: AnalyzeRequest | None = None,
) -> AnalysisRun:
    """Start a new analysis run. Returns 202 and a Location header to the status endpoint."""
    run = contract_stubs.run()
    response.headers["Location"] = f"/api/sessions/{session_id}/status?run_id={run.run_id}"
    return run


@router.post(route_path("runs", "cancel"), response_model=AnalysisRun, status_code=202)
@SlowLimiter.limit(limit_for("runs", "cancel"))
def cancel_run(request: Request, run_id: RunId) -> AnalysisRun:
    """Cancel an active run. Events produced so far are kept."""
    return contract_stubs.run()


@router.get(route_path("runs", "list"), response_model=RunList)
@SlowLimiter.limit(limit_for("runs", "list"))
def list_runs(request: Request, session_id: SessionId) -> RunList:
    """List runs of a session, newest first."""
    return RunList(items=[contract_stubs.run()])


@router.get(route_path("runs", "status"), response_model=RunStatusResponse)
@SlowLimiter.limit(limit_for("runs", "status"))
def get_run_status(
    request: Request, session_id: SessionId, run_id: RunId | None = Query(default=None),
) -> RunStatusResponse:
    """Status and progress of the latest run (or the given one)."""
    return contract_stubs.run_status()
