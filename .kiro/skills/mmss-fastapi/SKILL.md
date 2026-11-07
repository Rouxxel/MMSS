---
name: mmss-fastapi
description: "How to build FastAPI endpoints in the MMSS backend using the existing template. Use when adding or editing a router, service, error handler, rate limit, upload, video streaming (HTTP Range), health check, or OpenAPI export under backend/src. Covers config-driven routes, sync vs async handlers, problem+json errors, safe file paths, and testing with TestClient."
---

# FastAPI in MMSS

Project rules live in `.kiro/steering/coding-standards.md`. Endpoint behavior lives in `documentation/technical/API.md`. This skill is the how-to.

## Layout and flow

```text
router (thin)  ->  service (logic)  ->  resources/db, resources/storage, jobs
```

- One router file per resource in `src/api_endpoints/routers/<resource>_router.py`.
- Routers parse input, call one service function, return a response model. No logic in routers.
- Services raise `MmssError`. They never build HTTP responses.

## Config-driven routes (hybrid of the template)

The template reads prefix, tag, route, and limits from `config_file.json`. Because one router now holds several routes, use this shape:

```json
"sessions": {
  "endpoint_prefix": "/api/sessions",
  "endpoint_tag": "sessions",
  "routes": {
    "create":  { "endpoint_route": "",              "request_limit": 120, "unit_of_time_for_limit": "m" },
    "get_one": { "endpoint_route": "/{session_id}", "request_limit": 600, "unit_of_time_for_limit": "m" }
  }
}
```

Add one helper module once (`src/utils/route_config.py`) and reuse it:

```python
from src.core_specs.configuration.config_loader import config_loader

def resource_cfg(resource: str) -> dict:
    return config_loader["endpoints"][resource]

def route_cfg(resource: str, route: str) -> dict:
    return config_loader["endpoints"][resource]["routes"][route]

def limit_for(resource: str, route: str) -> str:
    r = route_cfg(resource, route)
    return f"{r['request_limit']}/{r['unit_of_time_for_limit']}"
```

```python
cfg = resource_cfg("sessions")
router = APIRouter(prefix=cfg["endpoint_prefix"], tags=[cfg["endpoint_tag"]])

@router.get(route_cfg("sessions", "get_one")["endpoint_route"], response_model=SessionDetail)
@SlowLimiter.limit(limit_for("sessions", "get_one"))
def get_session(request: Request, session_id: str, db: Session = Depends(get_db)) -> SessionDetail:
    return sessions_service.get_detail(db, session_id)
```

Rules:

- SlowAPI needs the `request: Request` parameter on every limited route.
- Polling routes (`status`, `events`, `detections`, incident reads) get 600/m. Upload gets 10/m. Everything else 120/m.
- Register every router in `main.py`.

## Sync vs async (matters for NFR-3)

The database layer is synchronous SQLAlchemy. A blocking call inside `async def` freezes the event loop and stalls every other request, including polling.

- DB-backed and file-backed routes use plain `def`. FastAPI runs them in a threadpool.
- Use `async def` only for routes that never block (for example a pure in-memory response).
- Never run detection, OpenCV decoding of whole videos, or LLM calls inside the API process. Those belong to the worker.

## Errors: RFC 9457 problem+json

```python
class MmssError(Exception):
    def __init__(self, type_: str, status: int, title: str, detail: str, errors: list | None = None):
        self.type, self.status, self.title, self.detail, self.errors = type_, status, title, detail, errors or []

async def mmss_error_handler(request: Request, exc: MmssError) -> JSONResponse:
    return JSONResponse(
        status_code=exc.status,
        media_type="application/problem+json",
        content={
            "type": f"https://mmss.local/errors/{exc.type}",
            "title": exc.title, "status": exc.status, "detail": exc.detail,
            "instance": str(request.url.path), "errors": exc.errors,
        },
    )
```

- Register handlers for `MmssError`, `HTTPException`, `RequestValidationError` (type `validation`, field list in `errors`), `RateLimitExceeded` (429), and a catch-all `Exception` (type `internal`, no stack trace, no secrets).
- Valid `type` values are the table in `API.md` section 3. Do not invent new ones without updating that table.

## App setup

```python
app = FastAPI(lifespan=lifespan, title="MMSS", version=settings.version,
              openapi_url="/api/openapi.json", docs_url="/api/docs")
```

- `API.md` says the schema is at `/api/openapi.json`, so set it explicitly.
- Run both `main.py` and `worker.py` from `backend/`, because `config_loader` reads a path relative to the working directory.
- Use `log_handler`, never `print`. Never log request bodies, file contents, or the LLM key.

## Uploads

- Reject early with the `Content-Length` header when it already exceeds `MAX_UPLOAD_MB`. FastAPI spools the multipart body to a temp file before your handler runs, so the cap alone does not protect disk.
- Copy in 1 MB chunks and keep a running byte count. Stop and return `video-too-large` when it passes the cap.
- `secure_file_io` writes whole files atomically and has no streaming writer. Either add a small `stream_to_file` helper to it (resolve the path, confirm it is inside `DATA_DIR`, write to a temp file, then `os.replace`) or do the same steps in `resources/storage`.
- Build paths only from server IDs. Never from `file.filename`.
- Validate by decoding with OpenCV, not by extension. See the `mmss-video-pipeline` skill.
- Needs `python-multipart` in `requirements.txt`.

## Video streaming with Range

Do not assume `FileResponse` handles `Range`. Test it first: send `Range: bytes=0-99` and expect `206` with `Content-Range`. If you get `200`, use a small handler:

```python
def parse_range(header: str, size: int) -> tuple[int, int] | None:
    units, _, spec = header.partition("=")
    if units.strip() != "bytes" or "," in spec:
        return None
    start_s, _, end_s = spec.strip().partition("-")
    try:
        if start_s == "":
            start, end = max(size - int(end_s), 0), size - 1
        else:
            start, end = int(start_s), (int(end_s) if end_s else size - 1)
    except ValueError:
        return None
    end = min(end, size - 1)
    return (start, end) if 0 <= start <= end < size else None

def iter_file(path, start: int, end: int, chunk: int = 1024 * 1024):
    with open(path, "rb") as fh:
        fh.seek(start)
        remaining = end - start + 1
        while remaining > 0:
            data = fh.read(min(chunk, remaining))
            if not data:
                break
            remaining -= len(data)
            yield data
```

Respond `206` with `Content-Range: bytes S-E/SIZE`, `Accept-Ranges: bytes`, and `Content-Length`. Respond `416` with `Content-Range: bytes */SIZE` for an unsatisfiable range. No header means a normal `200` with `Accept-Ranges: bytes`.

## OpenAPI export

`scripts/export_openapi.py` writes `contracts/openapi.json`:

```python
import json
from main import app
with open("../contracts/openapi.json", "w", encoding="utf-8") as fh:
    json.dump(app.openapi(), fh, indent=2, sort_keys=True)
    fh.write("\n")
```

Keep the output stable (sorted keys, trailing newline) so diffs show only real changes. A snapshot test fails if the file drifts from the app.

## Testing

- Use `TestClient(app)` and `app.dependency_overrides[get_db]` for a test session.
- Cover every error `type` you add with one test that checks status and `Content-Type: application/problem+json`.
- Test rate limits only in one dedicated test. Disable the limiter in other tests, or give tests a high limit.
- See `mmss-backend-testing` for fixtures.

## Pitfalls

- Template examples use `async def` with in-memory data. Do not copy that for DB routes.
- The template returns plain `HTTPException`. Use `MmssError`.
- `response_model` filters output. Return the model, not a dict with extra fields.
- Do not return `str(exc)` from the catch-all handler.

## v0.2 additions

- **Image endpoints** (`frames`, `preview-frame`, `live/frame`) only return bytes that came from a `RedactedFrame` or from a file the redactor wrote. Call `require_redacted` where bytes are produced.
- **Access dependency:** one `require_session` dependency validates the signed cookie when `MMSS_ACCESS_TOKEN` is set. Add it to every router except `health` and `auth`. Verify the cookie with `hmac.compare_digest`.
- **Live gate dependency:** one `require_live_enabled` dependency returns `live-disabled` when `LIVE_ENABLED`, the token, or the secret key is missing. Use it on `sources` and `live` routers.
- **New error types** (see API.md section 3): `auth-required`, `live-disabled`, `live-active`, `live-not-active`, `source-authorization-required`, `source-unreachable`, `source-in-use`, `detector-unavailable`, `redaction-unavailable`.
- **Never return** stream URLs with credentials, cookie values, tokens, or webhook URLs. `/api/system` returns flags only.
- **`/live/frame`** sets `Cache-Control: no-store` and the headers `X-Frame-Number`, `X-Captured-At`, `X-Video-Timestamp`. It is a plain `def` route that reads from an in-memory cache owned by the worker or a small shared store; do not decode video in the API process.
- **Rate limits:** login 10/m, live frame and status 600/m, alerts 600/m.
- **Config:** add `sources`, `live`, `alerts`, `auth`, `detectors` resources to `config_file.json` with the same route shape as other resources.
