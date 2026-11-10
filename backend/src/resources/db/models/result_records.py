"""
#############################################################################
### Result records
###
### @file result_records.py
### @author Sebastian Russo
### @date 2026
#############################################################################

Tables `detections`, `tracks`, `events` and `incidents`. All cascade from a run.
Face and plate coordinates are never stored here (INV-15).
"""

#Native imports
from datetime import datetime
from typing import Any, Optional

#Third-party imports
from sqlalchemy import Boolean, DateTime, Float, ForeignKey, Index, Integer, String, Text, UniqueConstraint, func
from sqlalchemy.dialects.postgresql import JSONB
from sqlalchemy.orm import Mapped, mapped_column

#Other files imports
from src.resources.db.base import Base


class DetectionRecord(Base):
    """One detection in one sampled frame."""

    __tablename__ = "detections"
    __table_args__ = (Index("ix_detections_run_frame", "run_id", "frame_number"),)

    detection_id: Mapped[str] = mapped_column(String(30), primary_key=True)
    run_id: Mapped[str] = mapped_column(String(30), ForeignKey("analysis_runs.run_id", ondelete="CASCADE"),
                                        nullable=False)
    frame_number: Mapped[int] = mapped_column(Integer, nullable=False)
    video_timestamp_seconds: Mapped[float] = mapped_column(Float, nullable=False)
    object_group: Mapped[str] = mapped_column(String(32), nullable=False)
    class_name: Mapped[str] = mapped_column(String(40), nullable=False)
    confidence: Mapped[float] = mapped_column(Float, nullable=False)
    x1: Mapped[float] = mapped_column(Float, nullable=False)
    y1: Mapped[float] = mapped_column(Float, nullable=False)
    x2: Mapped[float] = mapped_column(Float, nullable=False)
    y2: Mapped[float] = mapped_column(Float, nullable=False)
    track_id: Mapped[Optional[int]] = mapped_column(Integer)
    source_detector: Mapped[str] = mapped_column(String(40), nullable=False)
    attached_to: Mapped[Optional[Any]] = mapped_column(JSONB)
    overlaps_track_id: Mapped[Optional[int]] = mapped_column(Integer)


class TrackRecord(Base):
    """Per-track statistics for the run (used by the Vision Analysis agent)."""

    __tablename__ = "tracks"

    run_id: Mapped[str] = mapped_column(String(30), ForeignKey("analysis_runs.run_id", ondelete="CASCADE"),
                                        primary_key=True)
    track_id: Mapped[int] = mapped_column(Integer, primary_key=True)
    object_group: Mapped[str] = mapped_column(String(32), nullable=False)
    class_name: Mapped[str] = mapped_column(String(40), nullable=False)
    first_seen_seconds: Mapped[float] = mapped_column(Float, nullable=False)
    last_seen_seconds: Mapped[float] = mapped_column(Float, nullable=False)
    observed_frames: Mapped[int] = mapped_column(Integer, nullable=False)
    expected_frames: Mapped[int] = mapped_column(Integer, nullable=False)
    mean_confidence: Mapped[float] = mapped_column(Float, nullable=False)
    min_confidence: Mapped[float] = mapped_column(Float, nullable=False)


class EventRecord(Base):
    """A structured event with a run-scoped sequence number."""

    __tablename__ = "events"
    __table_args__ = (
        UniqueConstraint("run_id", "sequence", name="uq_events_run_sequence"),
        Index("ix_events_run_sequence", "run_id", "sequence"),
    )

    event_id: Mapped[str] = mapped_column(String(30), primary_key=True)
    run_id: Mapped[str] = mapped_column(String(30), ForeignKey("analysis_runs.run_id", ondelete="CASCADE"),
                                        nullable=False)
    session_id: Mapped[str] = mapped_column(String(30), nullable=False)
    camera_id: Mapped[str] = mapped_column(String(40), nullable=False)
    sequence: Mapped[int] = mapped_column(Integer, nullable=False)
    event_type: Mapped[str] = mapped_column(String(48), nullable=False)
    video_timestamp_seconds: Mapped[float] = mapped_column(Float, nullable=False)
    captured_at: Mapped[Optional[datetime]] = mapped_column(DateTime(timezone=True))
    frame_number: Mapped[int] = mapped_column(Integer, nullable=False)
    track_id: Mapped[Optional[int]] = mapped_column(Integer)
    object_type: Mapped[str] = mapped_column(String(32), nullable=False)
    class_name: Mapped[str] = mapped_column(String(40), nullable=False)
    zone_id: Mapped[Optional[str]] = mapped_column(String(30))
    confidence: Mapped[float] = mapped_column(Float, nullable=False)
    attributes: Mapped[Any] = mapped_column(JSONB, nullable=False)
    evidence_frames: Mapped[Any] = mapped_column(JSONB, nullable=False)


class IncidentRecord(Base):
    """A candidate incident. The unique key makes duplicates impossible (INV-7)."""

    __tablename__ = "incidents"
    __table_args__ = (
        UniqueConstraint("run_id", "rule_id", "subject_key", "start_event_id", name="uq_incidents_dedup"),
        Index("ix_incidents_session", "session_id"),
    )

    incident_id: Mapped[str] = mapped_column(String(30), primary_key=True)
    run_id: Mapped[str] = mapped_column(String(30), ForeignKey("analysis_runs.run_id", ondelete="CASCADE"),
                                        nullable=False)
    session_id: Mapped[str] = mapped_column(String(30), ForeignKey("sessions.session_id", ondelete="CASCADE"),
                                            nullable=False)
    camera_id: Mapped[str] = mapped_column(String(40), nullable=False)
    title: Mapped[str] = mapped_column(String(200), nullable=False)
    rule_id: Mapped[str] = mapped_column(String(32), nullable=False)
    subject_key: Mapped[str] = mapped_column(String(80), nullable=False)
    start_event_id: Mapped[str] = mapped_column(String(30), nullable=False)
    rules_triggered: Mapped[Any] = mapped_column(JSONB, nullable=False)
    track_id: Mapped[Optional[int]] = mapped_column(Integer)
    zone_id: Mapped[Optional[str]] = mapped_column(String(30))
    start_seconds: Mapped[float] = mapped_column(Float, nullable=False)
    end_seconds: Mapped[Optional[float]] = mapped_column(Float)
    status: Mapped[str] = mapped_column(String(32), nullable=False, default="open")
    review_priority: Mapped[Optional[str]] = mapped_column(String(8))
    priority_provisional: Mapped[bool] = mapped_column(Boolean, nullable=False, default=True)
    event_ids: Mapped[Any] = mapped_column(JSONB, nullable=False)
    summary: Mapped[Optional[str]] = mapped_column(Text)
    summary_provenance: Mapped[Optional[str]] = mapped_column(String(24))
    uncertainties: Mapped[Any] = mapped_column(JSONB, nullable=False)
    evidence_frames: Mapped[Any] = mapped_column(JSONB, nullable=False)
    verification_id: Mapped[Optional[str]] = mapped_column(String(30))
    alert_id: Mapped[Optional[str]] = mapped_column(String(30))
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False,
                                                 server_default=func.now())
    updated_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False,
                                                 server_default=func.now(), onupdate=func.now())
