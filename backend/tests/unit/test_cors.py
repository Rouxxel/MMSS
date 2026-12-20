"""
#############################################################################
### CORS fallback tests
###
### @file test_cors.py
### @author Sebastian Russo
### @date 2026
#############################################################################

CORS_ORIGINS is a fallback to the Next.js proxy: a listed origin gets CORS headers on a
preflight, and an empty value adds no CORS middleware at all.
"""

#Third-party imports
from fastapi import FastAPI
from fastapi.testclient import TestClient

#Other files imports
from main import add_cors
from src.api_endpoints.routers.health_router import router as health_router
from src.core_specs.configuration.settings import Settings
from src.resources.db.session import get_db
from src.utils.limiter import limiter

ORIGIN = "http://localhost:3000"


class _NoDb:
    """Stand-in session so the health route never opens a real database connection."""

    def execute(self, _statement):
        return None


def _client(cors_origins: str) -> TestClient:
    """A minimal app with the health router and CORS configured from ``cors_origins``."""
    test_app = FastAPI()
    test_app.state.limiter = limiter
    test_app.include_router(health_router)
    test_app.dependency_overrides[get_db] = _NoDb
    add_cors(test_app, Settings(cors_origins=cors_origins).cors_origin_list)
    return TestClient(test_app)


def _preflight(client: TestClient):
    return client.options(
        "/api/health",
        headers={
            "Origin": ORIGIN,
            "Access-Control-Request-Method": "GET",
            "Access-Control-Request-Headers": "Range",
        },
    )


def test_cors_origin_list_trims_and_drops_empty_entries():
    settings = Settings(cors_origins=" http://a.test , ,http://b.test,")
    assert settings.cors_origin_list == ["http://a.test", "http://b.test"]


def test_preflight_allows_configured_origin():
    response = _preflight(_client(ORIGIN))
    assert response.status_code == 200
    assert response.headers["access-control-allow-origin"] == ORIGIN
    assert response.headers["access-control-allow-credentials"] == "true"
    assert "range" in response.headers["access-control-allow-headers"].lower()


def test_simple_request_exposes_range_headers():
    response = _client(ORIGIN).get("/api/health", headers={"Origin": ORIGIN})
    exposed = response.headers["access-control-expose-headers"].lower()
    assert "content-range" in exposed and "accept-ranges" in exposed


def test_unlisted_origin_is_not_allowed():
    response = _client("http://other.test").options(
        "/api/health",
        headers={"Origin": ORIGIN, "Access-Control-Request-Method": "GET"},
    )
    assert "access-control-allow-origin" not in response.headers


def test_empty_cors_origins_adds_no_middleware():
    response = _preflight(_client(""))
    assert "access-control-allow-origin" not in response.headers
