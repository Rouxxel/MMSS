"""
#############################################################################
### Log context and structured formatting
###
### @file log_context.py
### @author Sebastian Russo
### @date 2026
#############################################################################

Structured JSON logging (NFR-12). `bind` attaches `session_id`, `run_id` and `incident_id` to
every log line written while it is active (per thread or request, through `contextvars`).
`JsonFormatter` writes one JSON object per line. `scrub` removes credentials from URLs and
secret-looking `key=value` pairs, so a library that puts a camera URL into an exception message
cannot leak it into the logs. Logs hold IDs, counts and messages: never frames, prompts or keys.
"""

#Native imports
import contextvars
import json
import logging
import re
from contextlib import contextmanager
from datetime import datetime, timezone
from typing import Iterator, Optional

ID_FIELDS = ("session_id", "run_id", "incident_id")
_ids: contextvars.ContextVar[dict] = contextvars.ContextVar("mmss_log_ids", default={})

#Path segments carry server-generated IDs: ses_..., run_..., inc_... (26 character ULID)
_PATH_ID = re.compile(r"/(ses|run|inc)_([0-9A-HJKMNP-TV-Z]{26})")
_PREFIX_FIELD = {"ses": "session_id", "run": "run_id", "inc": "incident_id"}
_URL_CREDENTIALS = re.compile(r"([A-Za-z][A-Za-z0-9+.\-]*://)[^\s/@'\"]+@")
_SECRET_PAIR = re.compile(r"(?i)\b(api[_-]?key|token|password|secret|authorization)(\s*[=:]\s*)([^\s,;'\"&]+)")


def scrub(text: str) -> str:
    """Hide credentials in URLs (`rtsp://user:pass@host` becomes `rtsp://***@host`) and secret pairs."""
    text = _URL_CREDENTIALS.sub(r"\1***@", text)
    return _SECRET_PAIR.sub(lambda m: f"{m.group(1)}{m.group(2)}***", text)


def current_ids() -> dict:
    """The IDs bound in this context."""
    return dict(_ids.get())


def ids_from_path(path: str) -> dict:
    """session_id / run_id / incident_id found in a URL path (first of each kind)."""
    found: dict = {}
    for prefix, rest in _PATH_ID.findall(path):
        found.setdefault(_PREFIX_FIELD[prefix], f"{prefix}_{rest}")
    return found


@contextmanager
def bind(**ids: Optional[str]) -> Iterator[None]:
    """Attach IDs (ignoring None and unknown names) to the log lines written inside the block."""
    merged = {**_ids.get(), **{k: v for k, v in ids.items() if v and k in ID_FIELDS}}
    token = _ids.set(merged)
    try:
        yield
    finally:
        _ids.reset(token)


def set_ids(**ids: Optional[str]) -> contextvars.Token:
    """Replace the bound IDs for the rest of this context; pass the token to `reset_ids`."""
    return _ids.set({k: v for k, v in ids.items() if v and k in ID_FIELDS})


def reset_ids(token: contextvars.Token) -> None:
    """Undo `set_ids`."""
    _ids.reset(token)


class ScrubFilter(logging.Filter):
    """Scrub the final message of every record."""

    def filter(self, record: logging.LogRecord) -> bool:
        record.msg = scrub(record.getMessage())
        record.args = ()
        return True


class JsonFormatter(logging.Formatter):
    """One JSON object per line: ts, level, logger, message, and the bound IDs."""

    def format(self, record: logging.LogRecord) -> str:
        payload = {
            "ts": datetime.fromtimestamp(record.created, timezone.utc).isoformat(timespec="milliseconds"),
            "level": record.levelname, "logger": record.name, "message": scrub(record.getMessage()),
        }
        payload.update(_ids.get())
        if record.exc_info:
            payload["exception"] = scrub(self.formatException(record.exc_info).splitlines()[-1])  #Type and message only
        return json.dumps(payload, ensure_ascii=False)
