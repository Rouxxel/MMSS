"""
#############################################################################
### Database engine and session factory
###
### @file session.py
### @author Sebastian Russo
### @date 2026
#############################################################################

Builds the SQLAlchemy engine lazily (no connection at import time) and offers a
``get_db`` dependency for the API plus a ``session_scope`` context manager for the
worker. One session per request or per unit of work. Never share a session
between threads.
"""

#Native imports
from contextlib import contextmanager
from functools import lru_cache
from typing import Iterator

#Third-party imports
from sqlalchemy import Engine, create_engine
from sqlalchemy.orm import Session, sessionmaker

#Other files imports
from src.core_specs.configuration.settings import get_settings


@lru_cache
def get_engine() -> Engine:
    """Return the process-wide engine (created on first use)."""
    return create_engine(get_settings().database_url, pool_pre_ping=True, future=True)


@lru_cache
def get_session_factory() -> sessionmaker[Session]:
    """Return the session factory bound to the engine."""
    return sessionmaker(bind=get_engine(), expire_on_commit=False, autoflush=False)


def get_db() -> Iterator[Session]:
    """FastAPI dependency that yields a session and always closes it."""
    session = get_session_factory()()
    try:
        yield session
    finally:
        session.close()


@contextmanager
def session_scope() -> Iterator[Session]:
    """Context manager for worker code: commit on success, roll back on error."""
    session = get_session_factory()()
    try:
        yield session
        session.commit()
    except Exception:
        session.rollback()
        raise
    finally:
        session.close()
