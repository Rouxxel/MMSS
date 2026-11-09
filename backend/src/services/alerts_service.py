"""
#############################################################################
### Alerts service
###
### @file alerts_service.py
### @author Sebastian Russo
### @date 2026
#############################################################################

Creates and updates the alert of an incident, lists alerts and records acknowledgements. The
alert text always comes from the fixed templates in `src.alerts.templates`; no model text is
ever used. There is one alert per incident. The only outbound channel is the optional
webhook: one POST when the alert is created, never retried, and only when both the setting and
the run configuration enable it. Acknowledging an alert is a human decision and does not
change the incident status.
"""

#Native imports
import base64
from datetime import datetime, timezone
from typing import Optional

#Third-party imports
import requests
from sqlalchemy import case, func, select
from sqlalchemy.orm import Session as DbSession

#Other files imports
from src.agents.candidates import CANDIDATE_RULES
from src.alerts.templates import alert_level, render_alert
from src.core_specs.configuration.settings import get_settings
from src.investigation.views import format_time
from src.models.alert import Alert, AlertAck, AlertChannel, AlertList
from src.resources.db.models import (
    AlertRecord, AnalysisRunRecord, IncidentRecord, SessionRecord, VerificationRecord,
)
from src.utils.custom_logger import log_handler
from src.utils.ids import new_id
from src.utils.problem_details import MmssError

WEBHOOK_TIMEOUT_SECONDS = 5.0


def to_alert(rec: AlertRecord) -> Alert:
    """ORM row to API model."""
    return Alert(
        alert_id=rec.alert_id, incident_id=rec.incident_id, level=rec.level, status=rec.status, message=rec.message,
        channels=[AlertChannel.model_validate(c) for c in rec.channels], acknowledged_by=rec.acknowledged_by,
        acknowledged_at=rec.acknowledged_at, acknowledged_note=rec.acknowledged_note, created_at=rec.created_at,
        updated_at=rec.updated_at,
    )


def _post_webhook(rec: AlertRecord) -> AlertChannel:
    """One POST of the fixed alert text. Failures are recorded, never retried. The URL is never logged."""
    now = datetime.now(timezone.utc)
    try:
        reply = requests.post(
            get_settings().alert_webhook_url.strip(), timeout=WEBHOOK_TIMEOUT_SECONDS,
            json={"text": rec.message, "level": rec.level, "alert_id": rec.alert_id, "incident_id": rec.incident_id},
        )
        if reply.status_code >= 400:
            return AlertChannel(channel="webhook", delivered=False, at=now, error=f"http_{reply.status_code}")
        return AlertChannel(channel="webhook", delivered=True, at=now)
    except requests.RequestException as exc:
        log_handler.warning(f"Webhook failed alert_id={rec.alert_id} error={type(exc).__name__}")
        return AlertChannel(channel="webhook", delivered=False, at=now, error=type(exc).__name__)


def sync_alert(db: DbSession, incident_id: str) -> Optional[AlertRecord]:
    """Create the incident's alert, or update it in place. Returns None when no alert is due."""
    incident = db.get(IncidentRecord, incident_id)
    if incident is None:
        return None
    run = db.get(AnalysisRunRecord, incident.run_id)
    alerts_cfg = (run.config or {}).get("alerts") or {}
    level = alert_level(incident.review_priority, alerts_cfg.get("min_priority", "medium"))
    if level is None:
        return None
    session = db.get(SessionRecord, incident.session_id)
    verdict = None
    if incident.rule_id in CANDIDATE_RULES:  #Only candidate incidents carry an automated check
        verdict = db.execute(select(VerificationRecord.verdict).where(VerificationRecord.incident_id == incident_id)
                             .order_by(VerificationRecord.created_at.desc())).scalars().first() or "unavailable"
    message = render_alert(level, incident.title, session.camera_id, format_time(incident.start_seconds), verdict)
    rec = db.execute(select(AlertRecord).where(AlertRecord.incident_id == incident_id)).scalar_one_or_none()
    if rec is not None:
        rec.level, rec.message = level, message
        db.commit()
        return rec
    rec = AlertRecord(alert_id=new_id("alr"), incident_id=incident_id, level=level, status="active", message=message,
                      channels=[AlertChannel(channel="in_app", delivered=True,
                                             at=datetime.now(timezone.utc)).model_dump(mode="json")])
    db.add(rec)
    incident.alert_id = rec.alert_id
    db.flush()
    if alerts_cfg.get("webhook_enabled") and get_settings().webhook_configured:
        rec.channels = [*rec.channels, _post_webhook(rec).model_dump(mode="json")]
    db.commit()
    log_handler.info(f"Alert created alert_id={rec.alert_id} incident_id={incident_id} level={level}")
    return rec


def _offset(cursor: Optional[str]) -> int:
    if not cursor:
        return 0
    try:
        return max(0, int(base64.urlsafe_b64decode(cursor.encode()).decode()))
    except Exception as exc:  # pylint: disable=broad-exception-caught
        raise MmssError("validation", 422, "Invalid cursor.") from exc


def list_alerts(db: DbSession, limit: int, cursor: Optional[str]) -> AlertList:
    """Active alerts first, then newest."""
    offset = _offset(cursor)
    rows = db.execute(
        select(AlertRecord).order_by(case((AlertRecord.status == "active", 0), else_=1),
                                     AlertRecord.created_at.desc(), AlertRecord.alert_id.desc())
        .offset(offset).limit(limit + 1)
    ).scalars().all()
    next_cursor = base64.urlsafe_b64encode(str(offset + limit).encode()).decode() if len(rows) > limit else None
    return AlertList(items=[to_alert(r) for r in rows[:limit]], next_cursor=next_cursor)


def acknowledge(db: DbSession, alert_id: str, body: AlertAck) -> Alert:
    """Record who acknowledged the alert and when. The incident is not touched."""
    rec = db.get(AlertRecord, alert_id)
    if rec is None:
        raise MmssError("not-found", 404, "Alert not found.")
    rec.status, rec.acknowledged_by, rec.acknowledged_note = "acknowledged", body.reviewer_name, body.note
    rec.acknowledged_at = datetime.now(timezone.utc)
    db.commit()
    db.refresh(rec)
    return to_alert(rec)


def for_incident(db: DbSession, incident_id: str) -> list[Alert]:
    """The incident's alert as a list (empty when none)."""
    return [to_alert(r) for r in db.execute(select(AlertRecord).where(AlertRecord.incident_id == incident_id)).scalars()]


def count_active(db: DbSession) -> int:
    """Alerts waiting for acknowledgement."""
    return db.execute(select(func.count()).select_from(AlertRecord).where(AlertRecord.status == "active")).scalar_one()
