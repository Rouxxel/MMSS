"""
#############################################################################
### Migration tests
###
### @file test_migrations.py
### @author Sebastian Russo
### @date 2026
#############################################################################

The ORM metadata matches the migrated schema, and the sessions table has the expected columns.
Migration 0009 turns existing videos into ready ones, adds session-scoped jobs, and downgrades
one step cleanly.
"""

#Third-party imports
from alembic import command
from alembic.autogenerate import compare_metadata
from alembic.config import Config
from alembic.migration import MigrationContext
from fastapi.testclient import TestClient
from sqlalchemy import inspect, text
from sqlalchemy.orm import Session

#Other files imports
from main import app
from src.resources.db.base import Base
from src.resources.db.session import get_db
from src.utils.ids import new_id
import src.resources.db.models  # noqa: F401  pylint: disable=unused-import
from tests.conftest import BACKEND_DIR, TEST_DATABASE_URL

INSERT_SESSION = text(
    "INSERT INTO sessions (session_id, name, camera_id, location, status, source_type) "
    "VALUES (:sid, 'Dock', 'SIM-CAM-01', 'Dock', 'video_uploaded', 'file')"
)
#Pre-0009 column list: no status, no preparation_error
INSERT_VIDEO = text(
    "INSERT INTO videos (video_id, session_id, original_filename, content_type, size_bytes, duration_seconds, "
    "frame_count, fps, width, height, codec, timestamp_source) "
    "VALUES (:vid, :sid, 'clip.mp4', 'video/mp4', 1024, 3.0, 30, 10.0, 64, 48, 'mp4v', 'container')"
)


def _alembic_config() -> Config:
    cfg = Config(str(BACKEND_DIR / "alembic.ini"))
    cfg.set_main_option("script_location", str(BACKEND_DIR / "src" / "resources" / "db" / "migrations"))
    cfg.set_main_option("sqlalchemy.url", TEST_DATABASE_URL.replace("%", "%%"))
    return cfg


def _columns(engine, table: str) -> set[str]:
    return {c["name"] for c in inspect(engine).get_columns(table)}


def test_orm_matches_migrations(db_engine):
    with db_engine.connect() as conn:
        ctx = MigrationContext.configure(conn, opts={"compare_type": True})
        diff = [d for d in compare_metadata(ctx, Base.metadata)
                if not (d[0] == "remove_table" and d[1].name == "alembic_version")]
    assert diff == []


def test_sessions_table_exists(db_engine):
    assert "sessions" in inspect(db_engine).get_table_names()


"""MIGRATION 0009-----------------------------------------------------------"""
def test_video_status_defaults_to_ready_in_the_database(db_session):
    sid, vid = new_id("ses"), new_id("vid")
    db_session.execute(INSERT_SESSION, {"sid": sid})
    db_session.execute(INSERT_VIDEO, {"vid": vid, "sid": sid})
    row = db_session.execute(
        text("SELECT status, preparation_error FROM videos WHERE video_id = :vid"), {"vid": vid}
    ).one()
    assert row.status == "ready" and row.preparation_error is None


def test_session_scoped_job_cascades_with_the_session(db_session):
    sid, job_id = new_id("ses"), new_id("job")
    db_session.execute(INSERT_SESSION, {"sid": sid})
    db_session.execute(
        text("INSERT INTO jobs (job_id, type, status, session_id, attempts, cancel_requested) "
             "VALUES (:jid, 'prepare_video', 'queued', :sid, 0, false)"),
        {"jid": job_id, "sid": sid},
    )
    db_session.execute(text("DELETE FROM sessions WHERE session_id = :sid"), {"sid": sid})
    assert db_session.execute(text("SELECT 1 FROM jobs WHERE job_id = :jid"), {"jid": job_id}).first() is None


def test_0009_downgrades_and_existing_videos_upgrade_to_ready(db_engine):
    cfg = _alembic_config()
    sid, vid = new_id("ses"), new_id("vid")
    try:
        command.downgrade(cfg, "-1")
        assert {"status", "preparation_error"}.isdisjoint(_columns(db_engine, "videos"))
        assert "session_id" not in _columns(db_engine, "jobs")
        #A video uploaded before 0009 existed
        with db_engine.begin() as conn:
            conn.execute(INSERT_SESSION, {"sid": sid})
            conn.execute(INSERT_VIDEO, {"vid": vid, "sid": sid})
        command.upgrade(cfg, "head")
        assert {"status", "preparation_error"} <= _columns(db_engine, "videos")
        assert "session_id" in _columns(db_engine, "jobs")

        with Session(bind=db_engine) as session:
            app.dependency_overrides[get_db] = lambda: session
            try:
                response = TestClient(app).get(f"/api/sessions/{sid}")
            finally:
                app.dependency_overrides.pop(get_db, None)
        assert response.status_code == 200
        video = response.json()["video"]
        assert video["video_id"] == vid
        assert video["status"] == "ready" and video["preparation_error"] is None
    finally:
        command.upgrade(cfg, "head")
        with db_engine.begin() as conn:
            conn.execute(text("DELETE FROM sessions WHERE session_id = :sid"), {"sid": sid})
