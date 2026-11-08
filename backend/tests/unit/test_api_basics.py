"""
#############################################################################
### API basics tests
###
### @file test_api_basics.py
### @author Sebastian Russo
### @date 2026
#############################################################################

Health, problem+json errors, OpenAPI snapshot, and ID helpers.
"""

#Native imports
import json
import re
from pathlib import Path

#Third-party imports
from fastapi.testclient import TestClient

#Other files imports
from main import app
from scripts.export_openapi import OUTPUT_PATH, render_schema
from src.resources.db.session import get_db
from src.utils.ids import PREFIXES, is_valid_id, new_id


def test_health_ok_with_db(db_client):
    response = db_client.get("/api/health")
    assert response.status_code == 200
    assert response.json()["status"] == "ok"


def test_health_503_when_db_fails():
    class BrokenSession:
        def execute(self, *_a, **_k):
            raise RuntimeError("down")

        def close(self):
            pass

    app.dependency_overrides[get_db] = lambda: BrokenSession()
    try:
        response = TestClient(app).get("/api/health")
    finally:
        app.dependency_overrides.pop(get_db, None)
    assert response.status_code == 503
    assert response.json()["db"] == "error"


def test_unknown_route_is_problem_json(client):
    response = client.get("/api/nope")
    assert response.status_code == 404
    assert response.headers["content-type"].startswith("application/problem+json")
    assert response.json()["type"].endswith("/not-found")


def test_method_not_allowed_is_problem_json(client):
    response = client.delete("/api/health")
    assert response.status_code == 405
    assert response.headers["content-type"].startswith("application/problem+json")


def test_validation_error_does_not_echo_input(client):
    response = client.get("/api/sessions/not-an-id")
    assert response.status_code == 422
    assert "not-an-id" not in json.dumps(response.json().get("errors", []))


def test_openapi_snapshot_is_current():
    assert Path(OUTPUT_PATH).read_text(encoding="utf-8") == render_schema(), (
        "contracts/openapi.json is stale; run python scripts/export_openapi.py"
    )


def test_ids_have_prefix_and_increase():
    for prefix in PREFIXES.values():
        first, second = new_id(prefix), new_id(prefix)
        assert is_valid_id(first, prefix)
        assert re.match(rf"^{prefix}_[0-9A-HJKMNP-TV-Z]{{26}}$", first)
        assert first < second


def test_new_id_rejects_unknown_prefix():
    try:
        new_id("zzz")
    except ValueError:
        return
    raise AssertionError("expected ValueError")
