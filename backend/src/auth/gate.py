"""
#############################################################################
### Access gate
###
### @file gate.py
### @author Sebastian Russo
### @date 2026
#############################################################################

One shared access token for one person on one machine (not a user system). When
`MMSS_ACCESS_TOKEN` is set, every route except health, auth and the API docs needs a signed
HTTP-only cookie. The cookie value is `expiry.signature`, where the signature is an HMAC of the
expiry with `MMSS_SECRET_KEY`, so no session store is needed. Cookies also cover `<img>`
requests for the live view. `require_live` is the single check used by every live router.
"""

#Native imports
import hashlib
import hmac
import time
from typing import Optional

#Third-party imports
from fastapi import Request

from src.core_specs.configuration.settings import get_settings
from src.utils.problem_details import MmssError

COOKIE_NAME = "mmss_session"
OPEN_PREFIXES = ("/api/health", "/api/auth", "/api/docs", "/api/openapi.json")


def _key() -> bytes:
    return get_settings().mmss_secret_key.get_secret_value().encode() or b"mmss-no-key"


def _sign(expiry: int) -> str:
    return hmac.new(_key(), str(expiry).encode(), hashlib.sha256).hexdigest()


def token_matches(candidate: str) -> bool:
    """Constant-time comparison with the configured token."""
    expected = get_settings().mmss_access_token.get_secret_value()
    return bool(expected) and hmac.compare_digest(candidate.encode(), expected.encode())


def make_cookie(now: Optional[float] = None) -> tuple[str, int]:
    """(cookie value, max age in seconds)."""
    max_age = get_settings().auth_cookie_hours * 3600
    expiry = int((now if now is not None else time.time()) + max_age)
    return f"{expiry}.{_sign(expiry)}", max_age


def cookie_valid(value: Optional[str], now: Optional[float] = None) -> bool:
    """True for an unexpired cookie with a correct signature."""
    if not value or "." not in value:
        return False
    raw, _, signature = value.partition(".")
    if not raw.isdigit() or int(raw) < (now if now is not None else time.time()):
        return False
    return hmac.compare_digest(signature, _sign(int(raw)))


def token_required() -> bool:
    """True when an access token is configured."""
    return bool(get_settings().mmss_access_token.get_secret_value())


def is_signed_in(request: Request) -> bool:
    """Whether the request carries a valid cookie."""
    return cookie_valid(request.cookies.get(COOKIE_NAME))


def access_gate(request: Request) -> None:
    """App-wide dependency. Wrong or missing cookie gives `auth-required` with no hint."""
    if not token_required() or request.url.path.startswith(OPEN_PREFIXES):
        return
    if not is_signed_in(request):
        raise MmssError("auth-required", 401, "Sign in to continue.")


def require_live() -> None:
    """Live endpoints need LIVE_ENABLED, an access token and a secret key."""
    if not get_settings().live_ready:
        raise MmssError("live-disabled", 409, "Live mode is not enabled on this server.")
