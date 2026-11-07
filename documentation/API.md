# MMSS API

| Field | Value |
| --- | --- |
| Document version | 0.1 (draft) |
| Base path | `/api` |
| Format | JSON (`application/json`), errors as `application/problem+json` |
| Auth | None in the MVP. Local-only deployment. |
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
| `zone-invalid` | 422 | Polygon is self-intersecting, too small, out of range, or has the wrong number of points. |
| `session-not-ready` | 409 | Analysis requested without a video, or without at least one zone. |
| `run-active` | 409 | Analysis requested while another run on the session is active. |
| `run-not-active` | 409 | Cancel requested for a finished run. |
| `incident-not-reviewable` | 409 | Review requested for an incident in `open`, `pending_analysis`, or `analyzing`. |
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
- On success, moves the file to `sessions/{id}/video/original.mp4`, stores `Video`, and sets session status `video_uploaded`.

Response `201`: `Video`.

**GET /api/sessions/{session_id}/video**

Returns the file with `Accept-Ranges: bytes` and handles `Range` requests with `206 Partial Content`, so the browser can seek. Confirm the installed Starlette version's `FileResponse` handles ranges; otherwise implement a small range handler.

**GET /api/sessions/{session_id}/preview-frame?t=12.5**

Returns a JPEG of the frame nearest to `t` (decoded on demand, max width 1280). Used by the zone editor before any run exists.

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
- MVP accepts exactly one zone. Multiple zones are a stretch goal; the schema already allows a list.
- Changing zones never alters past runs, because runs store a snapshot.

Response `200`: `{ "zones": [Zone] }`. Sets session status to `ready` when a video and at least one zone exist.

### 4.4 Analysis runs

**POST /api/sessions/{session_id}/analyze**

```json
{ "sampling_fps": 5.0, "confidence_threshold": 0.4 }
```

Both fields are optional and fall back to the defaults. `sampling_fps` is clamped to `[0.5, source fps]`. `confidence_threshold` must be in `[0.05, 0.95]`.

Creates an `AnalysisRun` with a config snapshot, enqueues an `analyze_run` job, and returns `202 Accepted` with the run and `Location: /api/sessions/{id}/status?run_id=...`.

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