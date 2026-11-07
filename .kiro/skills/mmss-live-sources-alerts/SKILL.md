---
name: mmss-live-sources-alerts
description: "How to build MMSS live camera sources, the live run job, the verification fast path, alerts, the optional webhook, retention, and the access gate. Use when writing or changing anything in backend/src/sources, verification, alerts, the live endpoints, auth, secrets, retention sweeps, the RTSP simulator, or when testing reconnects, frame dropping, alert latency, or the rule that alerts only go to the operator."
---

# Live sources, verification, and alerts

Design: `documentation/technical/LIVE_SOURCES.md` and `documentation/technical/DETECTION_PIPELINE.md` sections 7 and 8. Safety: `.kiro/steering/ai-safety.md` rules 8, 10, 11, 12. Redaction rules: `mmss-redaction-privacy`.

## Boundaries (read first)

- Live mode connects only to cameras the operator owns or is authorized to use. Sources are added by hand. There is no discovery, scanning, or public camera list. If a task seems to need one, stop and ask.
- Raw live frames live in memory only. Everything stored, served, or sent is a `RedactedFrame`.
- Alerts go to the operator only: in the app and, if configured, one message to the operator's own webhook. Nothing calls emergency services, sounds sirens, or controls devices.

## Gate

`LIVE_ENABLED` plus `MMSS_ACCESS_TOKEN` plus `MMSS_SECRET_KEY` must all be set. Otherwise source and live endpoints return `live-disabled`. Check this in one dependency used by every live router.

## Secrets

```python
from cryptography.fernet import Fernet
f = Fernet(settings.mmss_secret_key)          # a urlsafe base64 32-byte key
token = f.encrypt(url.encode()).decode()      # store this
url = f.decrypt(token.encode()).decode()      # only inside the reader
```

- Generate a key once: `Fernet.generate_key()`. Keep it in `.env`, not in the repo.
- Responses return `url_masked` (credentials replaced by `***`) and `has_credentials`. Test INV-20.
- Log the source ID and host only. Never the URL.
- Decrypt the URL as late as possible, inside the reader thread, and do not store it on long-lived objects.

## Source creation

- Request needs `authorization.confirmed = true`. Store `confirmed_by`, `confirmed_at`. Otherwise `source-authorization-required`.
- Validate the scheme (`rtsp`, `rtsps`, `http`, `https`) and length. Do not resolve or probe other hosts. The test endpoint probes only the stored URL.
- The test endpoint opens the stream, reads one frame, redacts it, returns it as a base64 JPEG, and closes the stream. Failure returns `source-unreachable` with no credentials in `detail`.

## Reading frames (RTSP through OpenCV)

Set the FFmpeg options before the first capture is created, once at process start:

```python
os.environ.setdefault("OPENCV_FFMPEG_CAPTURE_OPTIONS", "rtsp_transport;tcp")
cap = cv2.VideoCapture(url, cv2.CAP_FFMPEG)
```

Confirm the option string against your OpenCV build and add a timeout option if it supports one. Behavior varies by build and camera, so test with the real stack (spec gap G-9).

Reader thread keeps only the latest frame:

```python
class LatestFrameReader(threading.Thread):
    def run(self):
        backoff = 1.0
        while not self._stop.is_set():
            cap = cv2.VideoCapture(self._url(), cv2.CAP_FFMPEG)
            if not cap.isOpened():
                self._set("connecting"); cap.release()
                self._stop.wait(backoff); backoff = min(backoff * 2, 30.0); continue
            backoff = 1.0; self._set("online")
            last_retrieve = 0.0
            while not self._stop.is_set():
                if not cap.grab():              # drains the camera buffer
                    break
                now = time.monotonic()
                if now - last_retrieve >= self._min_interval:   # decode only when needed
                    ok, frame = cap.retrieve()
                    if ok:
                        with self._lock:
                            self._latest = (frame, now, datetime.now(UTC))
                        last_retrieve = now
            cap.release(); self._set("connecting")
```

- Re-create the capture on every reconnect. A stalled RTSP capture often cannot recover.
- `latest(max_age)` returns `None` when the stored frame is older than `LIVE_MAX_FRAME_AGE_SECONDS`.
- Health: `online`, `degraded` (late or dropping, or redaction failing), `offline` (no frame for `LIVE_OFFLINE_AFTER_SECONDS`).
- Inject a clock so tests can control time. Provide `FakeLiveSource` with scripted gaps and disconnects.

## Live run loop

```python
interval = 1.0 / sampling_fps
next_tick = time.monotonic()
while not cancelled():
    now = time.monotonic()
    if now < next_tick:
        time.sleep(min(next_tick - now, 0.05)); continue
    next_tick = max(next_tick + interval, now)        # skip missed ticks; never build a backlog
    got = reader.latest(max_age)
    if got is None:
        continue
    frame_bgr, mono, wall = got
    video_ts = mono - run_start                        # seconds since the run started
    process(frame_bgr, video_ts, wall)                 # same pipeline as file mode
```

- Same pipeline as file mode: general detector on the raw frame, redactor, bank, trackers, confirmation, events, rules.
- `video_timestamp_seconds` is monotonic seconds since start. `captured_at` is the UTC wall clock of the frame.
- The pre-roll buffer is a deque of `RedactedFrame` limited by `LIVE_PREROLL_SECONDS`. On incident open, write the pre-roll as redacted evidence.
- The live frame cache holds the latest annotated redacted JPEG for `GET /live/frame`.
- Property P-19: with a slow consumer the backlog never exceeds one frame and frame age stays under the limit.

## Verification fast path

`verify_incident` job, created when an incident opens:

1. For candidate rules: crop the redacted frame (padding 50%, full resolution) and run the second-opinion detector. Verdict: `confirmed`, `not_confirmed`, `inconclusive`.
2. If `VLM_ENABLED` and the rate limit allows: send up to three redacted crops through `VisionClient`. Validate the answer. Merge with the detector verdict (disagreement gives `inconclusive`). See `mmss-llm-agents`.
3. Store the `Verification`.
4. Compute the provisional priority with `priority_for(...)`.
5. Create or update the alert.

Rules:

- The job has its own timeout (`VLM_TIMEOUT_SECONDS` for the model step). On timeout store `unavailable` and continue to the alert.
- Never block the live pipeline on verification.
- A verdict never changes an incident status, dismisses it, or creates it.

## Alerts

```python
URGENT = ("Review recommended (urgent): {label} at {camera}, {time}. "
          "Automated check: {verdict}. Human review required.")
NOTICE = "Review recommended: {label} at {camera}, {time}. Automated check: {verdict}."

def render_alert(level, label, camera, display_time, verdict) -> str:
    return (URGENT if level == "urgent" else NOTICE).format(
        label=label, camera=camera, time=display_time, verdict=VERDICT_PHRASE[verdict])
```

- Templates are constants in a pure module. A model never writes alert text. Snapshot-test every level and verdict (P-20) and run the prohibited-term check over the outputs.
- Labels come from the same table as incident titles ("possible firearm-like object", "smoke-like region", ...). Camera and zone names are user-entered: strip control characters and cap length before formatting.
- Level: `urgent` for high priority, `notice` for medium. Low priority creates no alert by default (`alerts.min_priority`).
- One alert per incident. Verification updates it in place and bumps `updated_at`.
- Acknowledge: `POST /alerts/{id}/ack` with reviewer name and optional note. It stores who and when. It does not change the incident status.

### Webhook (optional)

```python
if settings.alert_webhook_url:
    try:
        httpx.post(settings.alert_webhook_url, timeout=5.0,
                   json={"text": message, "level": level, "alert_id": alert_id, "incident_id": incident_id})
        channel = {"channel": "webhook", "delivered": True}
    except httpx.HTTPError as exc:
        channel = {"channel": "webhook", "delivered": False, "error": type(exc).__name__}
```

- URL from the environment only. Off when empty.
- Payload is the template text plus IDs. No images, no URLs to media, no camera URLs.
- One attempt per alert creation, failures recorded and never retried in a loop. The alert exists in-app regardless.
- Tests use a local receiver that records requests: with the webhook off there are zero requests (S-22), with it on exactly one.

## Access gate

- `POST /api/auth/login` compares the token with `hmac.compare_digest`, sets a signed HTTP-only cookie (`SameSite=Lax`), and returns 204. The cookie value is `expiry.signature` where the signature is an HMAC of the expiry with `MMSS_SECRET_KEY`, so no session store is needed.
- A dependency verifies the cookie on every router except health and auth. Cookies also cover `<img>` requests for the live view.
- Rate limit login (10 per minute). Wrong token returns `auth-required` with no hint.
- This protects one person on one machine. It does not make internet exposure safe.

## Retention

Daily sweep in the worker: delete live runs finished more than `RETENTION_DAYS` ago (rows cascade) and their files. Test that recent data and simulator-mode data are untouched.

## Testing without a camera

1. Unit and integration tests: `FakeLiveSource` with a fake clock.
2. `file_loop` source with the real reader thread.
3. Compose dev profile `rtsp-sim`: a MediaMTX container plus an FFmpeg container looping a clip into it:

```text
ffmpeg -re -stream_loop -1 -i /clips/demo.mp4 -c copy -f rtsp rtsp://rtsp-sim:8554/demo
```

Pin image versions. Bind published ports to `127.0.0.1`. Use `-rtsp_transport tcp` on the FFmpeg side if the simulator rejects UDP.
4. Last: a team-owned camera, with everyone in view informed.

## Pitfalls

- Creating the capture before setting the FFmpeg options.
- Letting the live pipeline wait on the LLM or VLM.
- Accumulating a backlog instead of dropping frames.
- Logging the URL in an exception message (some libraries include it).
- Returning the raw frame "just for debugging".
- Letting the alert text include free text from a model.
