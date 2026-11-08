"""
#############################################################################
### Alert contracts
###
### @file alert.py
### @author Sebastian Russo
### @date 2026
#############################################################################

An alert is a message to the operator. Its text comes from a fixed template and
is never written by a model. Acknowledging an alert is a human decision and does
not change the incident status.
"""

#Native imports
from typing import Literal, Optional

#Third-party imports
from pydantic import AwareDatetime, Field

#Other files imports
from src.models.base import MmssModel, SchemaVersion
from src.models.enums import AlertLevel, AlertStatus
from src.models.id_types import AlertId, IncidentId

"""ALERT MODELS-----------------------------------------------------------"""
class AlertChannel(MmssModel):
    channel: Literal["in_app", "webhook"]
    delivered: bool
    at: Optional[AwareDatetime] = None
    error: Optional[str] = None


class Alert(MmssModel):
    schema_version: SchemaVersion = "1.0"
    alert_id: AlertId
    incident_id: IncidentId
    level: AlertLevel
    status: AlertStatus
    message: str = Field(min_length=1, max_length=600)
    channels: list[AlertChannel] = Field(default_factory=list)
    acknowledged_by: Optional[str] = Field(default=None, max_length=80)
    acknowledged_at: Optional[AwareDatetime] = None
    acknowledged_note: Optional[str] = Field(default=None, max_length=2000)
    created_at: AwareDatetime
    updated_at: AwareDatetime


class AlertAck(MmssModel):
    reviewer_name: str = Field(min_length=1, max_length=80)
    note: Optional[str] = Field(default=None, max_length=2000)


class AlertList(MmssModel):
    items: list[Alert]
    next_cursor: Optional[str] = None
