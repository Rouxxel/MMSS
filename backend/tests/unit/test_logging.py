"""
#############################################################################
### Structured logging tests
###
### @file test_logging.py
### @author Sebastian Russo
### @date 2026
#############################################################################

NFR-12: one JSON object per line with session_id, run_id and incident_id when bound, and no
credentials in any line, even when a library puts a camera URL into an exception message.
"""

#Native imports
import io
import json
import logging

#Third-party imports
import pytest
from fastapi.testclient import TestClient

from main import app
from src.resources.db.session import get_db
from src.utils import log_context
from src.utils.log_context import JsonFormatter, ScrubFilter, bind, ids_from_path, scrub

SID, RID, IID = ("ses_" + "0" * 26, "run_" + "1" * 26, "inc_" + "2" * 26)


@pytest.fixture()
def captured():
    """A logger writing JSON lines into a buffer."""
    stream = io.StringIO()
    handler = logging.StreamHandler(stream)
    handler.setFormatter(JsonFormatter())
    logger = logging.getLogger("mmss_test_json")
    logger.setLevel(logging.DEBUG)
    logger.handlers = [handler]
    logger.filters = [ScrubFilter()]
    logger.propagate = False
    yield logger, stream
    logger.handlers = []


def lines(stream) -> list[dict]:
    return [json.loads(line) for line in stream.getvalue().splitlines()]


def test_each_line_is_json_with_bound_ids(captured):
    logger, stream = captured
    logger.info("before")
    with bind(session_id=SID, run_id=RID, incident_id=None, other="ignored"):
        logger.info("inside")
        with bind(incident_id=IID):
            logger.warning("nested")
    logger.info("after")
    before, inside, nested, after = lines(stream)
    assert set(before) == {"ts", "level", "logger", "message"} and set(after) == set(before)  #IDs do not leak out
    assert inside["session_id"] == SID and inside["run_id"] == RID and "incident_id" not in inside
    assert nested["incident_id"] == IID and nested["level"] == "WARNING" and "other" not in nested


@pytest.mark.parametrize("text,expected", [
    ("open rtsp://admin:secretpass@192.168.1.20:554/stream1 failed", "open rtsp://***@192.168.1.20:554/stream1 failed"),
    ("GET https://user:pw@example.org/x", "GET https://***@example.org/x"),
    ("api_key=sk-12345 token: abc.def password=hunter2", "api_key=*** token: *** password=***"),
    ("plain message with no secrets", "plain message with no secrets"),
])
def test_scrub_removes_credentials(text, expected):
    assert scrub(text) == expected


def test_credentials_never_reach_a_log_line_even_through_exceptions(captured):
    logger, stream = captured
    try:
        raise RuntimeError("could not open rtsp://admin:secretpass@192.168.1.20/s")
    except RuntimeError:
        logger.exception("capture failed for %s", "rtsp://admin:secretpass@192.168.1.20/s")
    text = stream.getvalue()
    assert "secretpass" not in text and "admin:" not in text
    assert json.loads(text.splitlines()[0])["message"] == "capture failed for rtsp://***@192.168.1.20/s"


def test_ids_from_path():
    assert ids_from_path(f"/api/sessions/{SID}/live/status") == {"session_id": SID}
    assert ids_from_path(f"/api/runs/{RID}/frames/3") == {"run_id": RID}
    assert ids_from_path(f"/api/incidents/{IID}/review") == {"incident_id": IID}
    assert ids_from_path("/api/health") == {}


def test_api_requests_bind_ids_from_the_path(monkeypatch):
    seen = {}
    original = log_context.set_ids

    def spy(**ids):
        seen.update(ids)
        return original(**ids)

    class NoSession:
        """Stand-in for the DB session: the lookup finds nothing, so no database is ever opened."""

        def get(self, *_a, **_k):
            return None

        def close(self):
            pass

    monkeypatch.setattr(log_context, "set_ids", spy)
    monkeypatch.setitem(app.dependency_overrides, get_db, lambda: NoSession())
    response = TestClient(app).get(f"/api/sessions/{SID}")
    assert response.status_code == 404  #Reached the route and its stubbed lookup, not a DB error
    assert seen == {"session_id": SID}
