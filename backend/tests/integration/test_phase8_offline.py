"""
#############################################################################
### Phase 8 offline test
###
### @file test_phase8_offline.py
### @author Sebastian Russo
### @date 2026
#############################################################################

NFR-10 and the pre-demo check: with the text model, the vision model, live mode and the webhook off,
a scripted candidate goes through the whole path (pipeline, verification, investigation, alert,
report) without opening a single network connection except to the database. Every outbound connect()
that is not the test database fails the test.
"""

#Native imports
import socket
from urllib.parse import urlsplit

#Third-party imports
import pytest

from src.core_specs.configuration.settings import get_settings
from src.orchestration.orchestrator import investigate_incident
from src.verification.service import verify_incident
from tests.conftest import TEST_DATABASE_URL
from tests.integration.test_phase6_verification import alert_of, candidate, second_opinion
from tests.integration.test_phase5_pipeline import api, clip_bytes  # pylint: disable=unused-import


@pytest.fixture()
def only_database_connections(monkeypatch):
    """Fail any connect() that is not the database (host and port from the test database URL)."""
    db = urlsplit(TEST_DATABASE_URL.replace("+psycopg", ""))
    loopback = {"127.0.0.1", "::1", "localhost", db.hostname}  #Nothing on loopback leaves the machine
    attempts: list = []
    real_connect = socket.socket.connect

    def guarded(self, address):
        if isinstance(address, tuple) and address[0] in loopback:
            return real_connect(self, address)
        attempts.append(address)
        raise OSError(f"network access blocked in offline test: {address}")

    monkeypatch.setattr(socket.socket, "connect", guarded)
    yield attempts


def test_full_path_with_every_model_and_integration_off_opens_no_connection(
        api, db_session, clip_bytes, only_database_connections, monkeypatch):  # pylint: disable=redefined-outer-name
    settings = get_settings()
    assert not (settings.llm_enabled or settings.vlm_enabled or settings.live_enabled or settings.webhook_configured)
    _, incident = candidate(api, db_session, clip_bytes)
    assert verify_incident(db_session, incident.incident_id, second_opinion(0.7), None) == "confirmed"
    assert investigate_incident(db_session, incident.incident_id, None) == "awaiting_human_review"
    assert alert_of(db_session, incident.incident_id).level == "urgent"
    detail = api.get(f"/api/incidents/{incident.incident_id}").json()
    assert detail["report_available"] is True
    assert api.get(f"/api/incidents/{incident.incident_id}/report", params={"format": "markdown"}).status_code == 200
    assert only_database_connections == []  #Nothing tried to leave the machine
