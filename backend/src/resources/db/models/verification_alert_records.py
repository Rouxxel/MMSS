"""
#############################################################################
### Verification and alert records
###
### @file verification_alert_records.py
### @author Sebastian Russo
### @date 2026
#############################################################################

Tables `verifications` and `alerts`, both cascading from incidents. There is one alert per
incident (unique key); verification updates it in place. Crops are never stored: the
verifier works on in-memory crops of redacted frames.
"""

#Native imports
from datetime import datetime
from typing import Any, Optional

#Third-party imports
from sqlalchemy import DateTime, ForeignKey, Index, String, Text, func
from sqlalchemy.dialects.postgresql import JSONB
from sqlalchemy.orm import Mapped, mapped_column

from src.resources.db.base import Base


class VerificationRecord(Base):
    """A second check of a candidate (crop re-detection and/or a vision-language model)."""

    __tablename__ = "verifications"
    __table_args__ = (Index("ix_verifications_incident", "incident_id", "created_at"),)

    verification_id: Mapped[str] = mapped_column(String(30), primary_key=True)
    incident_id: Mapped[str] = mapped_column(String(30), ForeignKey("incidents.incident_id", ondelete="CASCADE"),
                                             nullable=False)
    method: Mapped[str] = mapped_column(String(16), nullable=False)
    model: Mapped[Optional[str]] = mapped_column(String(80))
    verdict: Mapped[str] = mapped_column(String(16), nullable=False)
    confidence: Mapped[Optional[str]] = mapped_column(String(8))
    object_description: Mapped[Optional[str]] = mapped_column(Text)
    visible_evidence: Mapped[Any] = mapped_column(JSONB, nullable=False)
    alternative_explanations: Mapped[Any] = mapped_column(JSONB, nullable=False)
    evidence_frames: Mapped[Any] = mapped_column(JSONB, nullable=False)
    generation: Mapped[Any] = mapped_column(JSONB, nullable=False)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False,
                                                 server_default=func.now())


class AlertRecord(Base):
    """The alert of an incident (message to the operator). Acknowledging does not change the incident."""

    __tablename__ = "alerts"

    alert_id: Mapped[str] = mapped_column(String(30), primary_key=True)
    incident_id: Mapped[str] = mapped_column(String(30), ForeignKey("incidents.incident_id", ondelete="CASCADE"),
                                             nullable=False, unique=True)
    level: Mapped[str] = mapped_column(String(8), nullable=False)
    status: Mapped[str] = mapped_column(String(16), nullable=False, default="active")
    message: Mapped[str] = mapped_column(Text, nullable=False)
    channels: Mapped[Any] = mapped_column(JSONB, nullable=False)
    acknowledged_by: Mapped[Optional[str]] = mapped_column(String(80))
    acknowledged_at: Mapped[Optional[datetime]] = mapped_column(DateTime(timezone=True))
    acknowledged_note: Mapped[Optional[str]] = mapped_column(Text)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False,
                                                 server_default=func.now())
    updated_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False,
                                                 server_default=func.now(), onupdate=func.now())
