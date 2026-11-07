# MMSS Live Sources

| Field | Value |
| --- | --- |
| Document version | 0.2 (draft) |
| Last updated | 2026-11-07 |
| Related | [ARCHITECTURE.md](ARCHITECTURE.md), [DETECTION_PIPELINE.md](DETECTION_PIPELINE.md), [PRIVACY_REDACTION.md](../quality/PRIVACY_REDACTION.md), [SAFETY_AND_PRIVACY.md](../quality/SAFETY_AND_PRIVACY.md), [API.md](API.md) |

Live mode lets MMSS analyze a camera stream as it arrives. It uses the same pipeline as uploaded files. Differences are in how frames arrive, how time is measured, and what is kept.

---

## 1. Authorization rule

MMSS connects only to cameras that the operator owns or is authorized to use.

- Sources are added by hand, one at a time, with a URL the operator already has.
- The form requires the operator to confirm: "I own this camera or I am authorized to monitor it." The confirmation, its time, and the reviewer name are stored.
- MMSS has no camera search, no port scanning, no lists of public cameras, and no guessing of passwords. Those would be unauthorized access, and they are out of scope (PROH-9).
- A camera that happens to be reachable from the internet is not a camera you are allowed to use.
- Streams that a publisher explicitly offers for public viewing, with terms that allow this use, are acceptable. Record the terms in the source notes.

## 2. Source types

| Kind | URL example | Notes |
| --- | --- | --- |
| `rtsp` | `rtsp://user:pass@192.168.1.20:554/stream1` | Most IP cameras |
| `http_mjpeg` | `http://192.168.1.21/video.mjpg` | Simple cameras |
| `file_loop` | local path | Development only. Loops a file as if it were live. Used for tests. |

## 3. Credentials and secrets

- URLs may contain credentials. Store the full URL encrypted at rest with a key from `MMSS_SECRET_KEY` (symmetric encryption, for example Fernet from the `cryptography` package that the template already depends on).
- API responses return a masked URL (`rtsp://***@192.168.1.20:554/stream1`) and a `has_credentials` flag. The full URL never leaves the server.
- Never log URLs with credentials. Log the host and source ID.
- Live mode refuses to start unless `MMSS_ACCESS_TOKEN` and `MMSS_SECRET_KEY` are set (section 9).

## 4. Connecting and reading frames

- Open with OpenCV using the FFmpeg backend. For RTSP, request TCP transport through the environment option `OPENCV_FFMPEG_CAPTURE_OPTIONS` (for example `rtsp_transport;tcp`) before opening. Confirm the option string against your OpenCV build.
- Run a reader thread that continuously grabs frames and keeps only the latest one. The pipeline takes the latest frame at each sampling tick. This drops frames when analysis is slower than the camera instead of building a backlog and a growing delay.
- A frame older than `LIVE_MAX_FRAME_AGE_SECONDS` (default 2.0) is skipped.
- Reconnect with exponential backoff (1, 2, 4, 8, up to 30 seconds). Re-create the capture object on each attempt, because a stalled RTSP capture often cannot recover.
- Source health:

| Status | Meaning |
| --- | --- |
| `connecting` | First connection or reconnect attempt in progress |
| `online` | Frames arriving, redaction working |
| `degraded` | Frames arriving late, many dropped, or redaction failing |
| `offline` | No frames for more than `LIVE_OFFLINE_AFTER_SECONDS` (default 15) |

## 5. Live runs

- A live run uses the `live_run` job type. It has no end by itself and stops on operator request or after `LIVE_MAX_RUN_HOURS` (default 12).
- Run status shows `processing` with `mode = live`. Progress has no percent. The UI shows elapsed time and frames per second.
- `MAX_LIVE_SOURCES` (default 1) limits concurrent live runs, because inference is CPU bound.
- Events and incidents behave as in file mode. A candidate's sequence ends when it is cleared or when the run stops.

## 6. Time model

- `video_timestamp_seconds` is seconds since the live run started, measured with a monotonic clock. Rules, dwell times, and sequence order use it.
- Every live frame and event also carries `captured_at`, the wall-clock UTC time of the frame. The UI shows both and labels wall-clock time "camera time (server clock)".
- If the camera's own clock matters, that is outside the MVP.

## 7. What is kept

| Data | Kept | Where | For how long |
| --- | --- | --- | --- |
| Raw frames | Never | Memory only | One frame at a time |
| Redacted pre-roll buffer | Yes, in memory | Worker | Last `LIVE_PREROLL_SECONDS` (default 10) |
| Redacted evidence frames | Yes | Data volume | `RETENTION_DAYS` (default 7) |
| Detections, events, incidents, reports | Yes | Database | `RETENTION_DAYS` |
| Alerts | Yes | Database | `RETENTION_DAYS` |
| Live view frames | Not stored | Served from the latest in-memory frame | Seconds |

- When an incident opens, the pre-roll frames are written as evidence, so the report can show the moments before the detection. They are already redacted.
- A daily sweep in the worker deletes live data older than `RETENTION_DAYS`.
- Deleting a session deletes its data immediately.

## 8. Serving the live view

The browser never receives the raw stream.

- `GET /api/sessions/{id}/live/frame` returns the latest redacted JPEG. With `annotate=true` the server draws boxes, class labels, and the zone on it. The response headers include the frame number and capture time.
- The UI polls this endpoint at the sampling rate (for example 2 to 5 times per second) and shows the image. Server-side annotation avoids timing mismatches between video and overlay.
- `GET /api/sessions/{id}/live/status` returns source health, frames per second, dropped frame count, and the latest events.

## 9. Access gate

Live data is more sensitive than uploaded test clips, so live mode adds a minimal gate.

- `MMSS_ACCESS_TOKEN` must be set to enable live mode.
- `POST /api/auth/login` with the token sets an HTTP-only session cookie. The API and frame endpoints require that cookie when the token is configured.
- Cookies work for `<img>` requests, which cannot send custom headers.
- This is a single shared secret for one person on one machine. It is not a user system. The stack still binds to `127.0.0.1` and must not be exposed to a network.

## 10. Testing without a camera

| Tool | Use |
| --- | --- |
| `FakeLiveSource` | Unit and integration tests. Yields scripted frames with scripted arrival gaps, drops, and disconnects. |
| `file_loop` source | Runs the real reader thread against a file |
| Local RTSP server (for example MediaMTX) with FFmpeg looping a clip | Development profile in Compose. Tests the real RTSP path end to end. Optional. |
| Real camera | Last step, only for a camera the team owns |

Scenarios to test: first connection fails then succeeds; stream stalls and reconnects; slow analysis drops frames and delay stays bounded; redaction failure marks the source degraded and nothing is stored; stop request ends the run; retention sweep deletes old data.

## 11. Operator checklist before pointing MMSS at a real place

- [ ] I own the camera or have written permission to use it.
- [ ] People who may be recorded have been informed where the law or policy requires it.
- [ ] Retention is set to the shortest period that serves the purpose.
- [ ] The stack runs on a private machine, bound to `127.0.0.1`, with the access token set.
- [ ] I understand that detections are candidates that need a human decision.
