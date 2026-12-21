"""
#############################################################################
### Shared test fixtures
###
### @file conftest.py
### @author Sebastian Russo
### @date 2026
#############################################################################

Fixtures for the MMSS backend tests: temp data dir, optional Postgres test
database (skipped when unreachable), a TestClient with the DB overridden, and
``prepare_uploaded_video`` to make an upload ``ready`` before a run or stream.
"""

#Native imports
import os
import tempfile
from contextlib import contextmanager
from pathlib import Path
from typing import Optional
from unittest.mock import patch

BACKEND_DIR = Path(__file__).resolve().parent.parent
os.chdir(BACKEND_DIR)
os.environ["RATE_LIMIT_ENABLED"] = "false"
os.environ.setdefault("DATA_DIR", tempfile.mkdtemp(prefix="mmss-data-"))

# The suite must not depend on the developer's backend/.env. A locally configured access
# token, LLM/VLM, or webhook changes test behavior (the access gate rejects unauthenticated
# TestClient requests, for example), so every integration test looks like it is failing for
# unrelated reasons. Force the model- and gate-affecting flags off here, before settings are
# imported anywhere, so real credentials in .env never reach the test process. Tests marked
# `llm` that need the real model turn it back on explicitly; the default run (`-m "not slow
# and not llm"`) excludes them, so this default-off value is correct for every test that runs
# by default.
os.environ["LLM_ENABLED"] = "false"
os.environ["VLM_ENABLED"] = "false"
os.environ["LIVE_ENABLED"] = "false"
os.environ["MMSS_ACCESS_TOKEN"] = ""
os.environ["MMSS_SECRET_KEY"] = ""
os.environ["ALERT_WEBHOOK_URL"] = ""

#Third-party imports
import pytest
from alembic import command
from alembic.config import Config
from fastapi.testclient import TestClient
from sqlalchemy import create_engine, select, text
from sqlalchemy.orm import Session

#Other files imports
import worker
from main import app
from src.perception.bank import DetectorBank
from src.redaction.redactor import FakeRedactor
from src.resources.db.models import JobRecord
from src.resources.db.session import get_db
from src.utils.secure_file_io import set_allowed_root

TEST_DATABASE_URL = os.getenv(
    "TEST_DATABASE_URL", "postgresql+psycopg://mmss:mmss@127.0.0.1:55432/mmss_test"
)


@pytest.fixture(autouse=True)
def no_verify_wait(monkeypatch):
    """Tests run no verify worker: do not wait for queued verify jobs before investigating."""
    from src.orchestration import orchestrator  # pylint: disable=import-outside-toplevel
    monkeypatch.setattr(orchestrator, "VERIFY_QUEUED_GRACE_SECONDS", 0.0)


@pytest.fixture(scope="session")
def data_dir() -> Path:
    """Temporary data directory confined for secure_file_io."""
    path = Path(os.environ["DATA_DIR"])
    path.mkdir(parents=True, exist_ok=True)
    set_allowed_root(str(path))
    return path


@pytest.fixture(scope="session")
def db_engine():
    """Engine for the test database with migrations applied. Skips when unreachable."""
    engine = create_engine(TEST_DATABASE_URL, pool_pre_ping=True, connect_args={"connect_timeout": 3})
    try:
        with engine.connect() as conn:
            conn.execute(text("SELECT 1"))
    except Exception:  # pylint: disable=broad-exception-caught
        engine.dispose()
        pytest.skip("test database not reachable (docker compose --profile test up -d db-test)")
    cfg = Config(str(BACKEND_DIR / "alembic.ini"))
    cfg.set_main_option("script_location", str(BACKEND_DIR / "src" / "resources" / "db" / "migrations"))
    cfg.set_main_option("sqlalchemy.url", TEST_DATABASE_URL.replace("%", "%%"))
    command.upgrade(cfg, "head")
    yield engine
    engine.dispose()


@pytest.fixture()
def db_session(db_engine):
    """Session inside a transaction that is rolled back after the test."""
    connection = db_engine.connect()
    transaction = connection.begin()
    session = Session(bind=connection, join_transaction_mode="create_savepoint", expire_on_commit=False)
    yield session
    session.close()
    transaction.rollback()
    connection.close()


@pytest.fixture()
def client() -> TestClient:
    """TestClient without a database (health uses a broken session in its own test)."""
    return TestClient(app)


@pytest.fixture()
def db_client(db_session):
    """TestClient whose get_db yields the rollback session."""
    app.dependency_overrides[get_db] = lambda: db_session
    yield TestClient(app)
    app.dependency_overrides.pop(get_db, None)


def prepare_uploaded_video(session_id: str, db: Optional[Session] = None) -> None:
    """
    Run the session's queued prepare_video job in-process so its video becomes ``ready``.

    Runs and streaming refuse a video that is still ``preparing`` (M2-05). The job runs on
    the test's rollback session (by default the one ``db_client`` hands the API) with a
    no-op FakeRedactor and no detector, so the stored file is the real WebM transcode.
    """
    db = db if db is not None else app.dependency_overrides[get_db]()
    job = db.execute(select(JobRecord).where(
        JobRecord.session_id == session_id, JobRecord.type == "prepare_video")).scalar_one()

    @contextmanager
    def shared():
        yield db

    with (
        patch.object(worker, "_session", shared),
        patch.object(worker, "cached_prepare_redactor", FakeRedactor),
        patch.object(worker, "cached_bank", lambda: DetectorBank([])),
    ):
        assert worker.handle_prepare_video(job) == "succeeded"
    job.status = "succeeded"
    db.commit()
