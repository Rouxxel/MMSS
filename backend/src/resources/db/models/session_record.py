"""
#############################################################################
### Session table
###
### @file session_record.py
### @author Sebastian Russo
### @date 2026
#############################################################################

ORM model of the ``sessions`` table (a simulation session: file or live). Named
``SessionRecord`` so it never clashes with SQLAlchemy's ``Session`` or the
Pydantic ``Session`` contract. Child tables arrive in later migrations and
reference this table with ``ON DELETE CASCADE``.
"""

#Native imports
from datetime import datetime
from typing import Optional

#Third-party imports
from sqlalchemy import DateTime, String, func
from sqlalchemy.orm import Mapped, mapped_column

#Other files imports
from src.resources.db.base import Base


class SessionRecord(Base):
    """One simulation session."""

    __tablename__ = "sessions"

    session_id: Mapped[str] = mapped_column(String(30), primary_key=True)
    name: Mapped[str] = mapped_column(String(120), nullable=False)
    camera_id: Mapped[str] = mapped_column(String(40), nullable=False)
    location: Mapped[str] = mapped_column(String(200), nullable=False, default="")
    simulated_start_time: Mapped[Optional[datetime]] = mapped_column(DateTime(timezone=True))
    status: Mapped[str] = mapped_column(String(32), nullable=False, default="created")
    source_type: Mapped[str] = mapped_column(String(16), nullable=False, default="file")
    source_id: Mapped[Optional[str]] = mapped_column(String(30))
    latest_run_id: Mapped[Optional[str]] = mapped_column(String(30))
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, server_default=func.now()
    )
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, server_default=func.now(), onupdate=func.now()
    )
