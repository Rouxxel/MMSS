"""
#############################################################################
### Source secrets
###
### @file secrets.py
### @author Sebastian Russo
### @date 2026
#############################################################################

Stream URLs may contain credentials. They are stored only as Fernet ciphertext with the key
from `MMSS_SECRET_KEY`. Responses carry a masked URL. Decrypt as late as possible (inside the
reader) and never log a URL: log the source ID and host only.
"""

#Native imports
from urllib.parse import urlsplit, urlunsplit

#Third-party imports
from cryptography.fernet import Fernet, InvalidToken

from src.core_specs.configuration.settings import get_settings
from src.utils.problem_details import MmssError

ALLOWED_SCHEMES = ("rtsp", "rtsps", "http", "https")


def _fernet() -> Fernet:
    key = get_settings().mmss_secret_key.get_secret_value()
    try:
        return Fernet(key.encode())
    except (ValueError, TypeError) as exc:
        raise MmssError("live-disabled", 409, "MMSS_SECRET_KEY is not a valid Fernet key.") from exc


def encrypt_url(url: str) -> str:
    """Ciphertext to store."""
    return _fernet().encrypt(url.encode()).decode()


def decrypt_url(token: str) -> str:
    """Plain URL. Call only inside the reader."""
    try:
        return _fernet().decrypt(token.encode()).decode()
    except InvalidToken as exc:
        raise MmssError("internal", 500, "The stored source URL could not be decrypted.") from exc


def mask_url(url: str) -> tuple[str, bool]:
    """(masked URL, has_credentials). Credentials become '***'; the path and query are kept out of the log-safe form."""
    parts = urlsplit(url)
    host = parts.hostname or ""
    if ":" in host:
        host = f"[{host}]"
    netloc = host + (f":{parts.port}" if parts.port else "")
    has_credentials = bool(parts.username or parts.password)
    if has_credentials:
        netloc = f"***@{netloc}"
    query = "?***" if parts.query else ""  #Query strings often carry tokens
    return urlunsplit((parts.scheme, netloc, parts.path, "", "")) + query, has_credentials


def host_of(url: str) -> str:
    """Host only, for logs."""
    return urlsplit(url).hostname or "unknown"


def validate_scheme(kind: str, url: str) -> None:
    """Reject schemes that do not fit the source kind. Nothing is resolved or probed here."""
    scheme = urlsplit(url).scheme.lower()
    if kind == "file_loop":
        return  #Development only; the path is checked when the reader opens it
    allowed = ("rtsp", "rtsps") if kind == "rtsp" else ("http", "https")
    if scheme not in allowed:
        raise MmssError("validation", 422, f"A {kind} source needs a URL starting with {' or '.join(allowed)}://.")
