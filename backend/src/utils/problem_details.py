"""
#############################################################################
### Problem details (RFC 9457) error handling
###
### @file problem_details.py
### @author Sebastian Russo
### @date 2026
#############################################################################

Every error leaves the API as ``application/problem+json`` with a stable ``type``
(see ``documentation/technical/API.md`` section 3). Services raise ``MmssError``;
this module turns it, framework HTTP errors, validation errors, rate limit hits,
and unexpected exceptions into the same shape. Responses never contain stack
traces, request bodies, secrets, or camera URLs.
"""

#Native imports
from typing import Any, Optional

#Third-party imports
from fastapi import FastAPI, Request
from fastapi.exceptions import RequestValidationError
from fastapi.responses import JSONResponse
from slowapi.errors import RateLimitExceeded
from starlette.exceptions import HTTPException as StarletteHTTPException

#Other files imports
from src.utils.custom_logger import log_handler

"""CONSTANTS-----------------------------------------------------------"""
ERROR_BASE_URI = "https://mmss.local/errors"
PROBLEM_MEDIA_TYPE = "application/problem+json"

#Default title per error type. Services may override the title.
ERROR_TITLES: dict[str, str] = {
    "validation": "Request validation failed",
    "not-found": "Not found",
    "video-too-large": "Video is too large",
    "video-unsupported-type": "Unsupported video type",
    "video-invalid": "Video could not be decoded",
    "video-too-long": "Video is too long",
    "video-already-uploaded": "Session already has a video",
    "video-not-ready": "Video is not ready",
    "zone-invalid": "Zone is invalid",
    "session-not-ready": "Session is not ready",
    "run-active": "A run is already active",
    "run-not-active": "Run is not active",
    "incident-not-reviewable": "Incident cannot be reviewed yet",
    "auth-required": "Authentication required",
    "live-disabled": "Live mode is disabled",
    "live-active": "A live run is already active",
    "live-not-active": "No live run is active",
    "source-authorization-required": "Camera authorization confirmation required",
    "source-unreachable": "Camera source is unreachable",
    "source-in-use": "Camera source is in use",
    "detector-unavailable": "Detector is unavailable",
    "redaction-unavailable": "Privacy redaction is unavailable",
    "method-not-allowed": "Method not allowed",
    "rate-limited": "Too many requests",
    "bad-request": "Bad request",
    "internal": "Internal server error",
}

#Status codes raised by the framework mapped to error types
HTTP_STATUS_TO_TYPE: dict[int, str] = {
    401: "auth-required",
    404: "not-found",
    405: "method-not-allowed",
    429: "rate-limited",
}


"""ERROR TYPE-----------------------------------------------------------"""
class MmssError(Exception):
    """
    Domain error raised by services and routers.

    Parameters:
        type_ (str): Stable error type suffix, for example ``video-invalid``.
        status (int): HTTP status code.
        detail (str): Human readable explanation. Must not contain secrets.
        title (str): Optional title. Defaults to the standard title of the type.
        errors (list): Optional list of field level problems.
    """

    def __init__(
        self,
        type_: str,
        status: int,
        detail: str = "",
        title: Optional[str] = None,
        errors: Optional[list[dict[str, Any]]] = None,
    ) -> None:
        super().__init__(detail or type_)
        self.type = type_
        self.status = status
        self.detail = detail
        self.title = title or ERROR_TITLES.get(type_, type_)
        self.errors = errors or []


def build_problem(
    request: Request,
    status: int,
    type_: str,
    detail: str = "",
    title: Optional[str] = None,
    errors: Optional[list[dict[str, Any]]] = None,
) -> dict[str, Any]:
    """Build the JSON body of a problem details response."""
    return {
        "type": f"{ERROR_BASE_URI}/{type_}",
        "title": title or ERROR_TITLES.get(type_, type_),
        "status": status,
        "detail": detail,
        "instance": str(request.url.path),
        "errors": errors or [],
    }


def problem_response(
    request: Request,
    status: int,
    type_: str,
    detail: str = "",
    title: Optional[str] = None,
    errors: Optional[list[dict[str, Any]]] = None,
    headers: Optional[dict[str, str]] = None,
) -> JSONResponse:
    """Return a ``JSONResponse`` with media type ``application/problem+json``."""
    return JSONResponse(
        status_code=status,
        media_type=PROBLEM_MEDIA_TYPE,
        content=build_problem(request, status, type_, detail, title, errors),
        headers=headers,
    )


"""HANDLERS-----------------------------------------------------------"""
async def mmss_error_handler(request: Request, exc: MmssError) -> JSONResponse:
    """Render a ``MmssError``."""
    return problem_response(request, exc.status, exc.type, exc.detail, exc.title, exc.errors)


async def http_exception_handler(request: Request, exc: StarletteHTTPException) -> JSONResponse:
    """Render framework HTTP errors (unknown route, wrong method, and so on)."""
    type_ = HTTP_STATUS_TO_TYPE.get(exc.status_code)
    if type_ is None:
        type_ = "internal" if exc.status_code >= 500 else "bad-request"
    detail = exc.detail if isinstance(exc.detail, str) else ""
    headers = dict(exc.headers) if exc.headers else None
    return problem_response(request, exc.status_code, type_, detail, headers=headers)


async def validation_error_handler(request: Request, exc: RequestValidationError) -> JSONResponse:
    """Render request validation errors. Input values are never echoed back."""
    errors = [
        {
            "field": ".".join(str(part) for part in err.get("loc", ())),
            "message": str(err.get("msg", "")),
            "type": str(err.get("type", "")),
        }
        for err in exc.errors()
    ]
    return problem_response(
        request, 422, "validation", "One or more fields are invalid.", errors=errors
    )


async def rate_limit_exceeded_handler(request: Request, exc: RateLimitExceeded) -> JSONResponse:
    """Render a rate limit hit as problem details with status 429."""
    host = request.client.host if request.client else "unknown"
    log_handler.warning(f"Rate limit exceeded for client {host} on {request.url.path}")
    return problem_response(
        request, 429, "rate-limited", "Request rate limit exceeded. Please try again later.",
        headers={"Retry-After": "60"},
    )


async def unhandled_exception_handler(request: Request, exc: Exception) -> JSONResponse:
    """Last resort. Logs the exception type only, never the message or a stack trace to the client."""
    log_handler.error(f"Unhandled {type(exc).__name__} on {request.method} {request.url.path}")
    return problem_response(request, 500, "internal", "An unexpected error occurred.")


def register_exception_handlers(app: FastAPI) -> None:
    """Install all problem details handlers on the application."""
    app.add_exception_handler(MmssError, mmss_error_handler)
    app.add_exception_handler(StarletteHTTPException, http_exception_handler)
    app.add_exception_handler(RequestValidationError, validation_error_handler)
    app.add_exception_handler(RateLimitExceeded, rate_limit_exceeded_handler)
    app.add_exception_handler(Exception, unhandled_exception_handler)
