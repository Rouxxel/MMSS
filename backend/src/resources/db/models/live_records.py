"""
#############################################################################
### Live records
###
### @file live_records.py
### @author Sebastian Russo
### @date 2026
#############################################################################

Tables `sources` and `live_frames`. A source row keeps the stream URL only as Fernet
ciphertext. `live_frames` holds ONE row per live run: the latest redacted (and annotated)
JPEG plus source health, overwritten on every processed frame and removed when the run ends.
It is how the worker hands the live view to the API process. Raw frames are never stored.
"""

#Native imports
from datetime import datetime
from typing import Optional

#Third-party imports
from sqlalchemy import Boolean, DateTime, Float, ForeignKey, Integer, LargeBinary, String, Text, func
from sqlalchemy.orm import Mapped, mapped_column

from src.resources.db.base import Base


class SourceRecord(Base):
    """A camera the operator owns or is authorized to use."""

    __tablename__ = "sources"

    source_id: Mapped[str] = mapped_column(String(30), primary_key=True)
    name: Mapped[str] = mapped_column(String(80), nullable=False)
    kind: Mapped[str] = mapped_column(String(16), nullable=False)
    url_encrypted: Mapped[str] = mapped_column(Text, nullable=False)
    url_masked: Mapped[str] = mapped_column(Text, nullable=False)
    has_credentials: Mapped[bool] = mapped_column(Boolean, nullable=False, default=False)
    authorization_confirmed_by: Mapped[str] = mapped_column(String(80), nullable=False)
    authorization_confirmed_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False,
                                                 server_default=func.now())


class LiveFrameRecord(Base):
    """Latest redacted frame and source health of a live run (one row per run)."""

    __tablename__ = "live_frames"

    run_id: Mapped[str] = mapped_column(String(30), ForeignKey("analysis_runs.run_id", ondelete="CASCADE"),
                                        primary_key=True)
    source_status: Mapped[str] = mapped_column(String(16), nullable=False, default="connecting")
    last_frame_age_seconds: Mapped[Optional[float]] = mapped_column(Float)
    fps: Mapped[float] = mapped_column(Float, nullable=False, default=0.0)
    dropped_frames: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    frame_number: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    video_timestamp_seconds: Mapped[float] = mapped_column(Float, nullable=False, default=0.0)
    captured_at: Mapped[Optional[datetime]] = mapped_column(DateTime(timezone=True))
    jpeg: Mapped[Optional[bytes]] = mapped_column(LargeBinary)
    jpeg_annotated: Mapped[Optional[bytes]] = mapped_column(LargeBinary)
    updated_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False,
                                                 server_default=func.now(), onupdate=func.now())
