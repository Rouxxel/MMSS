"""
#############################################################################
### Analysis records
###
### @file analysis_records.py
### @author Sebastian Russo
### @date 2026
#############################################################################

Tables `agent_findings`, `reports` and `reviews`. They cascade from incidents. Reviews are
append-only: the service never updates or deletes them.
"""

#Native imports
from datetime import datetime
from typing import Any, Optional

#Third-party imports
from sqlalchemy import DateTime, ForeignKey, Index, Integer, String, Text, UniqueConstraint, func
from sqlalchemy.dialects.postgresql import JSONB
from sqlalchemy.orm import Mapped, mapped_column

from src.resources.db.base import Base


class AgentFindingRecord(Base):
    """One agent step of an incident. A finding is stored per agent and version."""

    __tablename__ = "agent_findings"
    __table_args__ = (
        UniqueConstraint("incident_id", "agent_name", "agent_version", name="uq_findings_incident_agent_version"),
        Index("ix_findings_incident", "incident_id", "step"),
    )

    finding_id: Mapped[str] = mapped_column(String(30), primary_key=True)
    incident_id: Mapped[str] = mapped_column(String(30), ForeignKey("incidents.incident_id", ondelete="CASCADE"),
                                             nullable=False)
    step: Mapped[int] = mapped_column(Integer, nullable=False)  #Workflow order: 1 vision, 2 behavior, 3 risk, 4 investigator
    agent_name: Mapped[str] = mapped_column(String(40), nullable=False)
    agent_version: Mapped[str] = mapped_column(String(40), nullable=False)
    status: Mapped[str] = mapped_column(String(12), nullable=False)
    body: Mapped[Any] = mapped_column(JSONB, nullable=False)  #The full AgentFinding, validated by Pydantic
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False,
                                                 server_default=func.now())


class ReportRecord(Base):
    """The structured incident report."""

    __tablename__ = "reports"

    report_id: Mapped[str] = mapped_column(String(30), primary_key=True)
    incident_id: Mapped[str] = mapped_column(String(30), ForeignKey("incidents.incident_id", ondelete="CASCADE"),
                                             nullable=False, unique=True)
    body: Mapped[Any] = mapped_column(JSONB, nullable=False)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False,
                                                 server_default=func.now())


class ReviewRecord(Base):
    """A human review action. Append-only."""

    __tablename__ = "reviews"
    __table_args__ = (Index("ix_reviews_incident", "incident_id", "created_at"),)

    review_id: Mapped[str] = mapped_column(String(30), primary_key=True)
    incident_id: Mapped[str] = mapped_column(String(30), ForeignKey("incidents.incident_id", ondelete="CASCADE"),
                                             nullable=False)
    action: Mapped[str] = mapped_column(String(16), nullable=False)
    dismiss_reason: Mapped[Optional[str]] = mapped_column(String(32))
    note: Mapped[Optional[str]] = mapped_column(Text)
    reviewer_name: Mapped[str] = mapped_column(String(80), nullable=False)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False,
                                                 server_default=func.now())
