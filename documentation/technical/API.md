# MMSS API

| Field | Value |
| --- | --- |
| Document version | 0.2 (draft) |
| Base path | `/api` |
| Format | JSON (`application/json`), errors as `application/problem+json` |
| Auth | Optional access token (cookie session). Required when live mode is enabled. Local-only deployment. |
| Related | [DATA_CONTRACTS.md](DATA_CONTRACTS.md), [ARCHITECTURE.md](ARCHITECTURE.md) |

FastAPI generates the authoritative OpenAPI schema at `/api/openapi.json`. The frontend generates its TypeScript types from it. This document describes intent and behavior. Field-level shapes are in [DATA_CONTRACTS.md](DATA_CONTRACTS.md).

---

## 1. Endpoint summary

Endpoints from the blueprint are kept. Additions needed by the UI and privacy requirements are marked **new**.

| Method | Path | Purpose | Notes |
| --- | --- | --- | --- |
| GET | `/api/health` | Liveness and dependency status | **new** |
| GET | `/api/system` | Read-only settings for the Settings page | **new** |
| POST | `/api/sessions` | Create a simulation session | |
| GET | `/api/sessions` | List sessions | |
| GET | `/api/sessions/{session_id}` | Session details, video metadata, zones, latest run | |
| DELETE | `/api/sessions/{session_id}` | Delete a session and all its data | **new** |
| POST | `/api/sessions/{session_id}/video` | Upload the video (multipart) | |
| GET | `/api/sessions/{session_id}/video` | Stream the video with HTTP Range support | **new** |
| GET | `/api/sessions/{session_id}/preview-frame` | JPEG of a frame for the zone editor (`?t=seconds`) | **new** |
| GET | `/api/sessions/{session_id}/zones` | Get zones and rules | **new** |
| PUT | `/api/sessions/{session_id}/zones` | Replace zones and rules | Blueprint had POST. PUT matches replace semantics. |
| POST | `/api/sessions/{session_id}/analyze` | Start a new analysis run | Returns 202 |
| POST | `/api/runs/{run_id}/cancel` | Cancel an active run | **new** |
| GET | `/api/sessions/{session_id}/runs` | List runs | **new** |
| GET | `/api/sessions/{session_id}/runs/compare` | Compare two runs: configuration differences, event counts, matched incidents (`?base_run_id=&other_run_id=`) | **new**, stretch |
| GET | `/api/sessions/{session_id}/status` | Status and progress of the latest (or given) run | |
| GET | `/api/sessions/{session_id}/detections` | Detections grouped by frame, by time window | **new** |
| GET | `/api/sessions/{session_id}/events` | Events, incremental | |
| GET | `/api/sessions/{session_id}/incidents` | Incidents for a run | |
| GET | `/api/incidents` | Incident Center list across sessions | **new** |
| GET | `/api/incidents/{incident_id}` | Incident detail with findings and reviews | |
| POST | `/api/incidents/{incident_id}/review` | Record a human review action | |
| GET | `/api/incidents/{incident_id}/report` | Report as JSON or Markdown | |
| GET | `/api/runs/{run_id}/frames/{frame_number}` | Sampled frame JPEG (`?annotated=true&track_id=17`) | **new** |
| GET | `/api/stats` | Totals for the Overview dashboard | **new** |
| GET | `/api/scenarios` | Predefined scenario presets | **new**, fallback for the zone editor |
| GET | `/api/detectors` | Detector bank: adapters, groups, availability | **new** |
| POST | `/api/sources` | Create a camera source (authorization confirmation required) | **new** |
| GET | `/api/sources` | List camera sources | **new** |
| GET | `/api/sources/{source_id}` | Source details (masked URL) | **new** |
| DELETE | `/api/sources/{source_id}` | Delete a source and its stored credentials | **new** |
| POST | `/api/sources/{source_id}/test` | Test the connection, return one redacted preview frame | **new** |
| POST | `/api/sessions/{session_id}/live/start` | Start a live run on the session's source | **new**, returns 202 |
| POST | `/api/sessions/{session_id}/live/stop` | Stop the live run | **new**, returns 202 |
| GET | `/api/sessions/{session_id}/live/frame` | Latest redacted JPEG (`?annotate=true`) | **new** |
| GET | `/api/sessions/{session_id}/live/status` | Source health, fps, dropped frames, latest events | **new** |
| GET | `/api/alerts` | Alerts list, active first (`?limit=&cursor=`) | **new** |
| POST | `/api/alerts/{alert_id}/ack` | Acknowledge an alert (human decision) | **new** |
| POST | `/api/auth/login` | Exchange the access token for a session cookie | **new** |
| POST | `/api/auth/logout` | Clear the session cookie | **new** |
| GET | `/api/auth/me` | Whether the caller is signed in and whether a token is required | **new** |

Wherever a `run_id` query parameter is accepted and omitted, the session's latest run is used.

## 2. Conventions

- **Pagination:** list endpoints accept `limit` (default 50, max 200) and `cursor` (opaque). Responses include `next_cursor` (null at the end).
- **Incremental events:** `GET /events?after_sequence=N` returns events with `sequence > N`. The client stores the highest sequence it has seen. This is how the live timeline polls.
- **Timestamps:** request and response times in video seconds are floats named `*_seconds`.
- **Idempotency:** `PUT /zones` is idempotent. `POST /analyze` is not; it returns 409 if a run is already active.
- **Polling guidance:** while a run is `queued`, `processing`, or `investigating`, poll `/status` every 1 s and `/events?after_sequence=` every 1 s. Otherwise stop polling.

## 3. Errors

Errors follow RFC 9457 problem details.

```json
{
  "type": "https://mmss.local/errors/video-invalid",
  "title": "Video could not be decoded",
  "status": 422,
  "detail": "OpenCV could not read the first frame. The file may be corrupted or use an unsupported codec.",
  "instance": "/api/sessions/ses_01JC.../video",
  "errors": []
}
```

| `type` suffix | Status | When |
| --- | --- | --- |
| `validation` | 422 | Request body or query fails schema validation. `errors` lists fields. |
| `not-found` | 404 | Unknown session, run, incident, or frame. |
| `video-too-large` | 413 | Upload exceeds `MAX_UPLOAD_MB`. |
| `video-unsupported-type` | 415 | Extension or MIME type not allowed. |
| `video-invalid` | 422 | File does not decode, or metadata is missing or implausible. |
| `video-too-long` | 422 | Duration exceeds `MAX_VIDEO_SECONDS`. |
| `video-already-uploaded` | 409 | Session already has a video. Delete and recreate the session to replace it. |
| `video-not-ready` | 409 | Analysis or video streaming requested while the video is not `ready` (still `preparing`, or `failed`). |
| `zone-invalid` | 422 | Polygon is self-intersecting, too small, out of range, or has the wrong number of points. |
| `session-not-ready` | 409 | Analysis requested without a video, or without at least one zone. |
| `run-active` | 409 | Analysis requested while another run on the session is active. |
| `run-not-active` | 409 | Cancel requested for a finished run. |
| `incident-not-reviewable` | 409 | Review requested for an incident in `open`, `pending_analysis`, or `analyzing`. |
| `auth-required` | 401 | An access token is configured and the request has no valid session cookie. |
| `live-disabled` | 409 | Live mode is off, or `MMSS_ACCESS_TOKEN` or `MMSS_SECRET_KEY` is not set. |
| `live-active` | 409 | A live run is already active for the session or the source. |
| `live-not-active` | 409 | Stop or live frame requested when no live run is active. |
| `source-authorization-required` | 422 | Source creation without the authorization confirmation. |
| `source-unreachable` | 502 | Connection test failed. `detail` never includes credentials. |
| `source-in-use` | 409 | Delete requested for a source with an active live run. |
| `detector-unavailable` | 422 | A requested detector adapter has no weights available. |
| `redaction-unavailable` | 503 | The face detection model could not be loaded, so no run can start. |
| `method-not-allowed` | 405 | HTTP method not supported on the path. |
| `rate-limited` | 429 | Rate limit exceeded. |
| `bad-request` | 4xx | Other client errors raised by the framework. |
| `internal` | 500 | Unexpected error. `detail` never includes stack traces or secrets. |

## 4. Endpoint details

### 4.1 Sessions

**POST /api/sessions**

```json
{ "name": "Warehouse simulation", "camera_id": "SIM-CAM-01", "location": "Warehouse equipment area", "simulated_start_time": null }
```

Response `201 Created`: `Session`.

**GET /api/sessions** (`?status=&limit=&cursor=`)

Response `200`: `{ "items": [SessionSummary], "next_cursor": null }`. `SessionSummary` adds `incident_count` and `awaiting_review_count`.

**GET /api/sessions/{session_id}**

Response `200`: `{ "session": Session, "video": Video | null, "zones": [Zone], "latest_run": AnalysisRun | null }`.

**DELETE /api/sessions/{session_id}**

Cancels any active run, deletes all rows (cascade) and the session's directory on disk. Response `204 No Content`. If file deletion fails, the response is `500` and the session is marked for cleanup on the next worker sweep. The UI asks for confirmation before calling this.

### 4.2 Video

**POST /api/sessions/{session_id}/video** (`multipart/form-data`, field `file`)

- Allowed: `.mp4` with `video/mp4`.
- Streams to a temporary file in 1 MB chunks and stops at the size limit.
- Probes with OpenCV: must open, read the first frame, and report positive fps, frame count, width, and height.
- On success, keeps the file as `sessions/{id}/video/original.upload`, stores `Video` with `status = preparing`, queues a `prepare_video` job, and sets session status `video_uploaded` (or `ready` when a zone already exists).
- The `prepare_video` job redacts every frame into `sessions/{id}/video/redacted.webm` (WebM/VP8) and always deletes the raw upload. The video then becomes `ready` (`content_type` `video/webm`, `codec` `VP80`, `size_bytes` of the redacted file), or `failed` with a fixed label in `preparation_error` (`redaction_unavailable`, `redaction_failed`, `transcode_failed`, `preparation_failed`, or `stale` when the worker died). `GET /api/sessions/{id}` returns the current `video.status`.

Response `201`: `Video` (with `status = preparing`).

**GET /api/sessions/{session_id}/video**

Returns the redacted video with the record's content type (`video/webm`), `Accept-Ranges: bytes`, and `Range` support with `206 Partial Content`, so the browser can seek. An unsatisfiable range answers `416`. Answers `409 video-not-ready` until the video is `ready`, and `404 not-found` when the session has no video.

**GET /api/sessions/{session_id}/preview-frame?t=12.5**

Returns a redacted JPEG (faces and plates blurred) of the frame nearest to `t` (decoded on demand, max width 1280). The zone editor normally draws on the paused video element; this endpoint serves thumbnails and previews.

### 4.3 Zones

**PUT /api/sessions/{session_id}/zones**

```json
{
  "zones": [
    {
      "name": "Restricted equipment area",
      "polygon": [[0.52, 0.41], [0.88, 0.40], [0.93, 0.95], [0.49, 0.97]],
      "rules": { "alert_on_entry": false, "dwell_threshold_seconds": 30.0 }
    }
  ]
}
```

- Replaces all zones. Zone IDs are kept for zones sent back with their `zone_id`, and generated for new ones.
- Up to 8 zones per session, with different names (case and spacing ignored); otherwise `zone-invalid`. Zones may overlap. Each zone has its own rules, and each (track, zone) pair has its own entry, dwell and exit events and its own incident.
- Changing zones never alters past runs, because runs store a snapshot.

Response `200`: `{ "zones": [Zone] }`. Sets session status to `ready` when a video and at least one zone exist.

### 4.4 Analysis runs

**POST /api/sessions/{session_id}/analyze**

```json
{ "sampling_fps": 5.0, "confidence_threshold": 0.4 }
```

Both fields are optional and fall back to the defaults. `sampling_fps` is clamped to `[0.5, source fps]`. `confidence_threshold` must be in `[0.05, 0.95]`.

Answers `409 video-not-ready` unless the session's video is `ready`. Creates an `AnalysisRun` with a config snapshot, enqueues an `analyze_run` job, and returns `202 Accepted` with the run and `Location: /api/sessions/{id}/status?run_id=...`.

**GET /api/sessions/{session_id}/runs/compare** (`?base_run_id=&other_run_id=`)

Side-by-side comparison of two runs of one session, computed from the stored configuration snapshots, event counts and incidents. No model is involved and nothing is re-run. Without parameters it compares the latest run (`other`) with the run before it (`base`). With only `other_run_id` the base is the run before it; with only `base_run_id` the other is the latest run.

- `config_differences`: every setting that differs, as `{field, base, other}` with readable values (`off` for null or false). Zone rules are named by zone, for example `zone 'Left bay': dwell_threshold_seconds`.
- `event_counts`: per event type, the count in each run.
- `incidents`: one entry per finding. Incidents match when they have the same rule, zone, object group and class and their time intervals intersect (track numbers are not stable across runs). Outcome is `same`, `priority_changed`, `only_in_base` or `only_in_other`. Matching is greedy by largest overlap and deterministic.
- `summary` counts the four outcomes. `note` is a fixed sentence: a difference describes the effect of the configuration and does not say which run is right.
- `404 not-found` when the session has fewer than two runs, a run does not belong to the session, or there is no earlier or later run to pair with.

**POST /api/runs/{run_id}/cancel**

Sets `cancel_requested`. Response `202`. The run becomes `cancelled` within one sampled frame. Events and incidents produced so far are kept. Open incidents are closed with `video_end` semantics and investigated, so the user can still review them.

**GET /api/sessions/{session_id}/runs**

Response `200`: `{ "items": [AnalysisRun] }`, newest first.

**GET /api/sessions/{session_id}/status** (`?run_id=`)

```json
{
  "run_id": "run_01JC8Z9...",
  "status": "processing",
  "progress": { "frames_total": 376, "frames_processed": 140, "frames_failed": 0, "percent": 37.2 },
  "current_video_timestamp_seconds": 28.0,
  "counts": { "detections": 512, "events": 6, "incidents": 1 },
  "incidents_pending_analysis": 1,
  "error": null
}
```

### 4.5 Detections

**GET /api/sessions/{session_id}/detections?run_id=&from_seconds=0&to_seconds=30**

Window is at most 60 seconds.

```json
{
  "run_id": "run_01JC8Z9...",
  "sampling_fps": 5.0,
  "video": { "width": 1920, "height": 1080 },
  "frames": [
    {
      "frame_number": 120,
      "video_timestamp_seconds": 4.0,
      "detections": [
        { "track_id": 17, "class_name": "person", "confidence": 0.94, "bounding_box": { "x1": 120, "y1": 80, "x2": 260, "y2": 420 } }
      ]
    }
  ]
}
```

Frames with no detections are included with an empty list, so the client knows the frame was analyzed.

### 4.6 Events

**GET /api/sessions/{session_id}/events?run_id=&after_sequence=0&event_type=&track_id=&zone_id=&limit=200**

Response `200`: `{ "items": [Event], "last_sequence": 6, "run_status": "processing" }`, ordered by `sequence`.

### 4.7 Incidents

**GET /api/sessions/{session_id}/incidents?run_id=**

Response `200`: `{ "items": [IncidentSummary] }`, ordered by `start_seconds`.

**GET /api/incidents?status=&priority=&session_id=&limit=&cursor=**

Incident Center list. Default order: status (`awaiting_human_review` and `analysis_incomplete` first), then priority (`high` first), then `created_at` (newest first).

`IncidentSummary`: `incident_id`, `session_id`, `session_name`, `camera_id`, `title`, `review_priority`, `status`, `start_seconds`, `end_seconds`, `short_explanation` (first sentence of the summary, or the rule template text if there is no summary yet).

**GET /api/incidents/{incident_id}**

```json
{
  "incident": Incident,
  "events": [Event],
  "findings": [AgentFinding],
  "reviews": [Review],
  "report_available": true
}
```

Findings are ordered by workflow step. Missing steps (not yet run) are absent, not null.

**POST /api/incidents/{incident_id}/review**

```json
{ "action": "dismiss", "dismiss_reason": "authorized_activity", "note": "Scheduled inspection.", "reviewer_name": "Demo operator" }
```

Response `201`: `{ "review": Review, "incident_status": "dismissed" }`.

**GET /api/incidents/{incident_id}/report?format=json|markdown**

- `json` (default): `IncidentReport`.
- `markdown`: `text/markdown` with `Content-Disposition: attachment; filename="incident-{incident_id}.md"`.
- `404` with type `not-found` if the investigator has not produced a report yet.

### 4.8 Frames

**GET /api/runs/{run_id}/frames/{frame_number}?annotated=false&track_id=**

- Returns `image/jpeg` for a sampled frame of the run.
- `annotated=true` returns the evidence version with the box for `track_id` (and the zone polygon) drawn. Annotated frames are generated on first request and cached under `evidence/`.
- `404` if the frame was not sampled in that run.

### 4.9 Dashboard and system

**GET /api/stats**

```json
{ "sessions": 4, "videos_processed": 6, "events": 41, "incidents_awaiting_review": 2, "active_runs": 1, "recent_activity": [ { "type": "incident_created", "incident_id": "inc_...", "at": "2026-11-10T10:03:01Z" } ] }
```

**GET /api/system**

```json
{ "version": "0.1.0", "detector_model": "rfdetr-nano", "tracker": "bytetrack", "llm_enabled": true, "llm_model": "example-model", "defaults": { "sampling_fps": 5.0, "confidence_threshold": 0.4 }, "limits": { "max_upload_mb": 500, "max_video_seconds": 600 } }
```

Never includes the API key or base URL credentials.

**GET /api/scenarios**

Returns presets from `scenarios/*.json`: `{ "items": [ { "scenario_id": "warehouse-demo", "name": "...", "description": "...", "zones": [ZoneInput] } ] }`. The client applies a preset by sending its zones to `PUT /zones`.

**GET /api/health**

`200 { "status": "ok", "db": "ok", "worker_heartbeat_age_seconds": 3 }`. Returns `503` if the database is unreachable.

## 5. Additions in version 0.2

### 5.1 Analysis request and detectors

`POST /api/sessions/{session_id}/analyze` accepts two more optional fields:

```json
{ "sampling_fps": 5.0, "confidence_threshold": 0.4, "detectors": ["general", "weapons"], "thresholds": { "firearm_candidate": 0.55, "smoke": 0.4 } }
```

- `detectors` lists adapter names to enable. Default: every available adapter. An unavailable name returns `detector-unavailable`.
- `thresholds` overrides per-group confidence thresholds (range `[0.05, 0.95]`). `confidence_threshold` stays the default for groups without an override.
- There is no field to turn redaction off.

`GET /api/detectors`:

```json
{ "items": [
  { "name": "general", "groups": ["person", "animal", "vehicle"], "model": "rfdetr-nano", "available": true, "every_n_frames": 1 },
  { "name": "weapons", "groups": ["firearm_candidate", "bladed_candidate", "blunt_candidate"], "model": "rfdetr-weapons-v1", "available": false, "reason": "weights not installed" }
] }
```

`GET /api/detections` frames now include `object_group`, `class_name`, `attached_to`, and `overlaps_track_id` per detection (see DATA_CONTRACTS section 5.2).

`GET /api/sessions/{id}/events` accepts `object_group` as a filter.

### 5.2 Incident detail

`GET /api/incidents/{incident_id}` adds `verifications` (newest first) and `alerts`:

```json
{ "incident": Incident, "events": [Event], "findings": [AgentFinding], "verifications": [Verification], "alerts": [Alert], "reviews": [Review], "report_available": true }
```

### 5.3 Sources

**POST /api/sources**

```json
{ "name": "Loading dock camera", "kind": "rtsp", "url": "rtsp://user:pass@192.168.1.20:554/stream1", "authorization": { "confirmed": true, "confirmed_by": "Demo operator" } }
```

- Requires `authorization.confirmed = true`, otherwise `source-authorization-required`.
- Requires live mode enabled (`live-disabled` otherwise).
- The URL is encrypted at rest. The response is a `Source` with `url_masked`.
- Response `201`.

**POST /api/sources/{source_id}/test**

Opens the stream, reads one frame, redacts it, and returns `{ "status": "online", "preview": "<redacted JPEG as base64>" }`. On failure returns `source-unreachable`. The preview is redacted. The stream is closed afterwards.

**DELETE /api/sources/{source_id}**: `204`, or `source-in-use`.

### 5.4 Live runs

**POST /api/sessions/{session_id}/live/start**: the session must have `source_type = live`, a source, and a zone is optional. Creates a run with `mode = live`, enqueues `live_run`, returns `202`. Errors: `live-disabled`, `live-active`, `redaction-unavailable`.

**POST /api/sessions/{session_id}/live/stop**: sets the cancel flag. `202`. The run closes open incidents and moves to a final state.

**GET /api/sessions/{session_id}/live/frame?annotate=true**

- Returns `image/jpeg`: the latest redacted frame, with boxes, class labels, and zones drawn when `annotate=true`.
- Headers: `X-Frame-Number`, `X-Captured-At`, `X-Video-Timestamp`.
- `Cache-Control: no-store`.
- `live-not-active` (409) when no run is active.

**GET /api/sessions/{session_id}/live/status**

```json
{
  "run_id": "run_01JC8Z9...",
  "source": { "source_id": "src_01JC8Z...", "status": "online", "last_frame_age_seconds": 0.4 },
  "elapsed_seconds": 612.4,
  "fps": 4.8,
  "dropped_frames": 12,
  "redaction": { "frames_redacted": 2938, "frames_dropped": 0 },
  "counts": { "detections": 4021, "events": 17, "incidents": 2, "active_alerts": 1 },
  "last_sequence": 17
}
```

Live events are read with the same `GET /events?after_sequence=` endpoint.

### 5.5 Alerts

**GET /api/alerts?status=&level=&limit=&cursor=** returns `{ "items": [Alert], "next_cursor": null }`, newest first, active alerts first.

**POST /api/alerts/{alert_id}/ack**

```json
{ "reviewer_name": "Demo operator", "note": "Looked at it. Checking on site." }
```

Response `200`: the updated `Alert`. This records a human decision on the alert. It does not change the incident status.

### 5.6 Auth

- `POST /api/auth/login` with `{ "token": "..." }` sets an HTTP-only, same-site cookie and returns `204`. A wrong token returns `auth-required` (401) with no hint.
- When `MMSS_ACCESS_TOKEN` is set, every endpoint except `/api/health`, `/api/auth/*` requires the cookie. The cookie also covers `<img>` and `<video>` requests.
- `GET /api/auth/me` returns `{ "required": true, "signed_in": false }`.
- Rate limit: 10 login attempts per minute.

### 5.7 System and stats

`GET /api/system` adds: `live_enabled`, `redaction` (`{ "face_model": "yunet", "plate_mode": "fallback" }`), `vlm_enabled`, `vlm_model`, `webhook_configured` (boolean only), `retention_days`, `policy_version`, and the detector list. It never returns keys, URLs, or tokens.

`GET /api/stats` adds `active_alerts` and `live_runs`.
