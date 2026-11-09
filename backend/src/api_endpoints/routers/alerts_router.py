"""
#############################################################################
### Alerts router
###
### @file alerts_router.py
### @author Sebastian Russo
### @date 2026
#############################################################################

List alerts and acknowledge them. Alerts go to the operator only. 
"""

#Third-party imports
from fastapi import APIRouter, Depends, Query, Request
from sqlalchemy.orm import Session as DbSession

#Other files imports
from src.api_endpoints.routers.shared import ERROR_RESPONSES
from src.models.alert import Alert, AlertAck, AlertList
from src.models.id_types import AlertId
from src.resources.db.session import get_db
from src.services import alerts_service
from src.utils.limiter import limiter as SlowLimiter
from src.utils.route_config import limit_for, resource_cfg, route_path

"""API ROUTER-----------------------------------------------------------"""
cfg = resource_cfg("alerts")
router = APIRouter(prefix=cfg["endpoint_prefix"], tags=[cfg["endpoint_tag"]], responses=ERROR_RESPONSES)


@router.get(route_path("alerts", "list"), response_model=AlertList)
@SlowLimiter.limit(limit_for("alerts", "list"))
def list_alerts(
    request: Request, limit: int = Query(default=50, ge=1, le=200), cursor: str | None = Query(default=None),
    db: DbSession = Depends(get_db),
) -> AlertList:
    """List alerts, active first."""
    return alerts_service.list_alerts(db, limit, cursor)


@router.post(route_path("alerts", "ack"), response_model=Alert)
@SlowLimiter.limit(limit_for("alerts", "ack"))
def acknowledge_alert(request: Request, alert_id: AlertId, body: AlertAck, db: DbSession = Depends(get_db)) -> Alert:
    """Acknowledge an alert. A human decision; the incident status does not change."""
    return alerts_service.acknowledge(db, alert_id, body)
