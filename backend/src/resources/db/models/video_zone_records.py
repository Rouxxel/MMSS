"""
#############################################################################
### Video and zone records
###
### @file video_zone_records.py
### @author Sebastian Russo
### @date 2026
#############################################################################

SQLAlchemy tables `videos` and `zones`. Both cascade from `sessions`.
"""

#Native imports
from datetime import datetime
from typing import Any, Optional

#Third-party imports
from sqlalchemy import BigInteger, DateTime, Float, ForeignKey, Integer, String, func
from sqlalchemy.dialects.postgresql import JSONB
from sqlalchemy.orm import Mapped, mapped_column

#Other files imports
from src.resources.db.base import Base


class VideoRecord(Base):
    """Metadata of the one uploaded video of a session."""

    __tablename__ = "videos"

    video_id: Mapped[str] = mapped_column(String(30), primary_key=True)
    session_id: Mapped[str] = mapped_column(
        String(30), ForeignKey("sessions.session_id", ondelete="CASCADE"), nullable=False, unique=True
    )
    original_filename: Mapped[str] = mapped_column(String(255), nullable=False)
    content_type: Mapped[str] = mapped_column(String(100), nullable=False)
    size_bytes: Mapped[int] = mapped_column(BigInteger, nullable=False)
    duration_seconds: Mapped[float] = mapped_column(Float, nullable=False)
    frame_count: Mapped[int] = mapped_column(Integer, nullable=False)
    fps: Mapped[float] = mapped_column(Float, nullable=False)
    width: Mapped[int] = mapped_column(Integer, nullable=False)
    height: Mapped[int] = mapped_column(Integer, nullable=False)
    codec: Mapped[str] = mapped_column(String(16), nullable=False)
    timestamp_source: Mapped[str] = mapped_column(String(16), nullable=False)
    uploaded_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, server_default=func.now()
    )
    #Redacted transcode state: preparing | ready | failed (rows from before 0009 are ready)
    status: Mapped[str] = mapped_column(String(16), nullable=False, default="ready", server_default="ready")
    #Fixed failure label, never exception text; null unless status is failed
    preparation_error: Mapped[Optional[str]] = mapped_column(String(200))


class ZoneRecord(Base):
    """A polygon zone with its rules. Polygon and rules are validated by Pydantic on the way in."""

    __tablename__ = "zones"

    zone_id: Mapped[str] = mapped_column(String(30), primary_key=True)
    session_id: Mapped[str] = mapped_column(
        String(30), ForeignKey("sessions.session_id", ondelete="CASCADE"), nullable=False, index=True
    )
    name: Mapped[str] = mapped_column(String(80), nullable=False)
    polygon: Mapped[Any] = mapped_column(JSONB, nullable=False)
    rules: Mapped[Any] = mapped_column(JSONB, nullable=False)
    position: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, server_default=func.now()
    )
