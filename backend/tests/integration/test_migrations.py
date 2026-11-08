"""
#############################################################################
### Migration tests
###
### @file test_migrations.py
### @author Sebastian Russo
### @date 2026
#############################################################################

The ORM metadata matches the migrated schema, and the sessions table has the expected columns.
"""

#Third-party imports
from alembic.autogenerate import compare_metadata
from alembic.migration import MigrationContext
from sqlalchemy import inspect

#Other files imports
from src.resources.db.base import Base
import src.resources.db.models  # noqa: F401  pylint: disable=unused-import


def test_orm_matches_migrations(db_engine):
    with db_engine.connect() as conn:
        ctx = MigrationContext.configure(conn, opts={"compare_type": True})
        diff = [d for d in compare_metadata(ctx, Base.metadata)
                if not (d[0] == "remove_table" and d[1].name == "alembic_version")]
    assert diff == []


def test_sessions_table_exists(db_engine):
    assert "sessions" in inspect(db_engine).get_table_names()
