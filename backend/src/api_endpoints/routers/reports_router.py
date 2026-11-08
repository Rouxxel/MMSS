"""
#############################################################################
### Reports router
###
### @file reports_router.py
### @author Sebastian Russo
### @date 2026
#############################################################################

The incident report as JSON or Markdown. Stub data until B4.6.
"""

#Native imports
from typing import Literal

#Third-party imports
from fastapi import APIRouter, Query, Request
from fastapi.responses import PlainTextResponse

#Other files imports
from src.api_endpoints.routers.shared import ERROR_RESPONSES
from src.models.id_types import IncidentId
from src.models.report import IncidentReport
from src.services import contract_stubs
from src.utils.limiter import limiter as SlowLimiter
from src.utils.route_config import limit_for, resource_cfg, route_path

"""API ROUTER-----------------------------------------------------------"""
cfg = resource_cfg("reports")
router = APIRouter(prefix=cfg["endpoint_prefix"], tags=[cfg["endpoint_tag"]], responses=ERROR_RESPONSES)


def _markdown(report: IncidentReport) -> str:
    lines = [f"# {report.title}", "", f"Review priority: {report.review_priority}", "", report.summary.text, "",
             "## Timeline", ""]
    lines += [f"- {t.display_time} {t.description}" for t in report.timeline]
    lines += ["", "## Limitations", "", report.limitations, ""]
    return "\n".join(lines)


@router.get(route_path("reports", "get"), response_model=IncidentReport,
            responses={200: {"content": {"text/markdown": {"schema": {"type": "string"}}}}})
@SlowLimiter.limit(limit_for("reports", "get"))
def get_report(
    request: Request, incident_id: IncidentId,
    format: Literal["json", "markdown"] = Query(default="json"),  # pylint: disable=redefined-builtin
):
    """The report as JSON (default) or as a Markdown attachment."""
    report = contract_stubs.report()
    if format == "markdown":
        return PlainTextResponse(
            _markdown(report), media_type="text/markdown",
            headers={"Content-Disposition": f'attachment; filename="incident-{incident_id}.md"'},
        )
    return report
