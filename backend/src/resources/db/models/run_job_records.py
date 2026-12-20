"""
#############################################################################
### Run, job and frame records
###
### @file run_job_records.py
### @author Sebastian Russo
### @date 2026
#############################################################################

SQLAlchemy tables `analysis_runs`, `jobs` and `frames`. Runs cascade from sessions;
jobs and frames cascade from runs, and session-scoped jobs (no run) cascade from sessions. Redaction counters are integers only: faces and
plates are counted, never stored.
"""

#Native imports
from datetime import datetime
from typing import Any, Optional

#Third-party imports
from sqlalchemy import Boolean, DateTime, Float, ForeignKey, Index, Integer, String, Text, func
from sqlalchemy.dialects.postgresql import JSONB
from sqlalchemy.orm import Mapped, mapped_column

#Other files imports
from src.resources.db.base import Base


class AnalysisRunRecord(Base):
    """One analysis run with its configuration snapshot and progress."""

    __tablename__ = "analysis_runs"

    run_id: Mapped[str] = mapped_column(String(30), primary_key=True)
    session_id: Mapped[str] = mapped_column(
        String(30), ForeignKey("sessions.session_id", ondelete="CASCADE"), nullable=False, index=True
    )
    mode: Mapped[str] = mapped_column(String(8), nullable=False, default="file")
    status: Mapped[str] = mapped_column(String(32), nullable=False, default="queued")
    config: Mapped[Any] = mapped_column(JSONB, nullable=False)
    frames_total: Mapped[Optional[int]] = mapped_column(Integer)
    #Size of the source frames of a live run (file runs read it from the video row)
    frame_width: Mapped[Optional[int]] = mapped_column(Integer)
    frame_height: Mapped[Optional[int]] = mapped_column(Integer)
    frames_processed: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    frames_failed: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    current_video_timestamp: Mapped[Optional[float]] = mapped_column(Float)
    detections_count: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    events_count: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    incidents_count: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    frames_redacted: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    frames_dropped: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    faces_blurred: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    plates_blurred: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    error: Mapped[Optional[str]] = mapped_column(Text)
    started_at: Mapped[Optional[datetime]] = mapped_column(DateTime(timezone=True))
    finished_at: Mapped[Optional[datetime]] = mapped_column(DateTime(timezone=True))
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, server_default=func.now()
    )


class JobRecord(Base):
    """A unit of background work claimed by the worker."""

    __tablename__ = "jobs"
    __table_args__ = (Index("ix_jobs_type_status_created", "type", "status", "created_at"),)

    job_id: Mapped[str] = mapped_column(String(30), primary_key=True)
    type: Mapped[str] = mapped_column(String(32), nullable=False)
    status: Mapped[str] = mapped_column(String(16), nullable=False, default="queued")
    run_id: Mapped[Optional[str]] = mapped_column(
        String(30), ForeignKey("analysis_runs.run_id", ondelete="CASCADE"), index=True
    )
    #Session-scoped work without a run (prepare_video)
    session_id: Mapped[Optional[str]] = mapped_column(
        String(30), ForeignKey("sessions.session_id", ondelete="CASCADE"), index=True
    )
    incident_id: Mapped[Optional[str]] = mapped_column(String(30))
    attempts: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    cancel_requested: Mapped[bool] = mapped_column(Boolean, nullable=False, default=False)
    locked_at: Mapped[Optional[datetime]] = mapped_column(DateTime(timezone=True))
    heartbeat_at: Mapped[Optional[datetime]] = mapped_column(DateTime(timezone=True))
    error: Mapped[Optional[str]] = mapped_column(Text)
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, server_default=func.now()
    )


class FrameRecord(Base):
    """A sampled and stored (redacted) frame of a run."""

    __tablename__ = "frames"

    run_id: Mapped[str] = mapped_column(
        String(30), ForeignKey("analysis_runs.run_id", ondelete="CASCADE"), primary_key=True
    )
    frame_number: Mapped[int] = mapped_column(Integer, primary_key=True)
    video_timestamp_seconds: Mapped[float] = mapped_column(Float, nullable=False)
