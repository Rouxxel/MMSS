"""
#############################################################################
### Prefixed ULID identifiers
###
### @file ids.py
### @author Sebastian Russo
### @date 2026
#############################################################################

Generates and validates the server-side identifiers used across MMSS, such as
``ses_01JC8Z...``. IDs are a short prefix, an underscore, and a 26 character
ULID (Crockford base32). They sort by creation time. Generation is monotonic
inside one process, so two IDs made in the same millisecond still sort in the
order they were made. Clients never choose IDs.
"""

#Native imports
import os
import re
import threading
import time

#Third-party imports
from ulid import ULID

"""CONSTANTS-----------------------------------------------------------"""
#Prefix for each entity (see DATA_CONTRACTS.md section 1)
PREFIXES: dict[str, str] = {
    "session": "ses",
    "video": "vid",
    "zone": "zon",
    "run": "run",
    "detection": "det",
    "event": "evt",
    "incident": "inc",
    "finding": "fnd",
    "report": "rpt",
    "review": "rev",
    "job": "job",
    "source": "src",
    "verification": "ver",
    "alert": "alr",
}

#Crockford base32 without I, L, O, U
ULID_CHARS = "0-9A-HJKMNP-TV-Z"
ULID_BODY_PATTERN = rf"[{ULID_CHARS}]{{26}}"

_lock = threading.Lock()
_last_value = 0


def id_pattern(prefix: str) -> str:
    """Regex (as a string) matching IDs with the given prefix."""
    return rf"^{re.escape(prefix)}_{ULID_BODY_PATTERN}$"


def new_ulid() -> str:
    """Return a new 26 character ULID that is strictly greater than the previous one."""
    global _last_value  # pylint: disable=global-statement,invalid-name
    with _lock:
        millis = time.time_ns() // 1_000_000
        value = (millis << 80) | int.from_bytes(os.urandom(10), "big")
        if value <= _last_value:
            value = _last_value + 1
        _last_value = value
    return str(ULID.from_int(value))


def new_id(prefix: str) -> str:
    """Return a new prefixed ID. ``prefix`` must be one of the known prefixes."""
    if prefix not in PREFIXES.values():
        raise ValueError(f"Unknown ID prefix: {prefix}")
    return f"{prefix}_{new_ulid()}"


def is_valid_id(value: str, prefix: str) -> bool:
    """True when ``value`` is a well formed ID with the given prefix."""
    return re.match(id_pattern(prefix), value) is not None
