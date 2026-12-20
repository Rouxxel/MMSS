# MMSS Testing Strategy

| Field | Value |
| --- | --- |
| Document version | 0.2 (draft) |
| Last updated | 2026-11-07 |
| Related | [DATA_CONTRACTS.md](../technical/DATA_CONTRACTS.md) section 4 (invariants), [DEMO_SCENARIOS.md](../product/DEMO_SCENARIOS.md), [RUNTIME_AGENTS.md](../technical/RUNTIME_AGENTS.md) |

The simulator makes MMSS unusually testable: the same video and configuration can be replayed any number of times. Most logic downstream of the detector is pure Python, so it can be tested without a model or a video.

---

## 1. Test levels

| Level | Location | Runs | Uses real model? | Uses real LLM? |
| --- | --- | --- | --- | --- |
| Unit | `backend/tests/unit/` | Every change (hook) | No | No |
| Property | `backend/tests/property/` | Every change (hook) | No | No |
| Integration | `backend/tests/integration/` | Before merge | No (FakeDetector) | No (StubClient) |
| Scenario (scripted) | `backend/tests/scenarios/` | Before merge | No (scripted detections) | No |
| Scenario (real video) | `backend/tests/scenarios/` marked `slow` | Daily and before demo recording | Yes | No |
| LLM evaluation | `backend/tests/llm_eval/` marked `llm` | Manually | Yes | Yes |
| Frontend unit and property | `frontend/**/*.test.ts(x)` | Every frontend change (hook) | n/a | n/a |
| End-to-end | `frontend/e2e/` (Playwright) | Before demo recording | Yes | No (stub) |

Commands (to be finalized during setup):

```text
cd backend;  python -m pytest -m "not slow and not llm"
cd backend;  python -m pytest -m slow
cd frontend; npm run lint; npm run typecheck; npx vitest --run
```

## 2. Test doubles

| Double | Replaces | Behavior |
| --- | --- | --- |
| `FakeDetector` | RF-DETR | Returns detections from a scripted JSON timeline (`{frame_number: [boxes]}`). Lets scenario tests describe "a person walks into the zone at 19 s" without footage. |
| `SyntheticVideoSource` | `FileVideoSource` | Yields blank frames at a given fps and duration with correct timestamps. |
| Real tracker | (not replaced) | ByteTrack runs on fake detections, so tracking behavior is exercised. Tests that need exact track IDs use a `PassthroughTracker` that copies IDs from the script. |
| `StubClient` | LLM | Returns scripted responses keyed by agent and prompt version. Can return invalid JSON, ungrounded references, prohibited terms, or timeouts on demand. |
| Temporary data dir and database | Real storage | Each integration test gets a fresh `DATA_DIR` and a Postgres schema (via a `testcontainers` Postgres or the Compose `db` service). |

## 3. Unit tests

| Area | Cases |
| --- | --- |
| Video metadata | Valid MP4; zero fps; zero frames; corrupted header; wrong extension with valid content; valid extension with non-video content. |
| Timestamp mapping | Constant frame rate; container timestamps vs computed; fallback selection when container timestamps are non-monotonic. |
| Sampler | Step computation for 30/5, 25/5, 29.97/5, 24/30 (step clamps to 1); frame 0 always included. |
| Zone geometry | Valid polygon; self-intersecting rejected; fewer than 3 points rejected; out-of-range coordinates rejected; tiny area rejected; boundary point counts as inside. |
| Anchor point | Bottom-center computation and normalization. |
| Zone state machine | Entry debounce; exit debounce; flicker at boundary produces no events; dwell event emitted once; exit on track lost; exit on video end. |
| Track lifecycle | Track ends after the lost timeout; track ends at video end. |
| Incident rules | Opens on dwell; opens on entry only when `alert_on_entry`; dedup; upgrade from `restricted_entry` to `prolonged_presence`; closes on exit. |
| Priority policy | Boundaries: exactly 2x threshold is `high`; just under is `medium`; entry only is `low`. |
| Agent cores | Each signal in the Vision agent table; Behavior pattern checks; Investigator evidence selection order and dedup. |
| Templates | Snapshot tests for each agent template and timeline description. |
| Schemas | Each contract rejects extra fields, invalid enums, and out-of-range values. |
| API | Problem details shape for each error type in [API.md](../technical/API.md). |

## 4. Property-based tests

Hypothesis (backend) and fast-check (frontend). Each property references the invariant it checks.

| ID | Property | Generator | Invariant |
| --- | --- | --- | --- |
| P-1 | For any fps in `[1, 120]`, frame count, and sampling fps, sampled frame numbers are strictly increasing, start at 0, and timestamps are non-decreasing. | fps, frame count, sampling fps | INV-1 |
| P-2 | For any sequence of inside/outside observations for one track and zone, the emitted zone events alternate entry, exit, starting with entry, and every entry is closed by the end. | Random boolean sequences with random gaps | INV-3 |
| P-3 | For any observation sequence and threshold, at most one dwell event occurs per stay, it lies between entry and exit, and its `dwell_seconds >= threshold`. | Boolean sequences, threshold in `[1, 120]` | INV-4 |
| P-4 | For any stay shorter than the threshold, no dwell event is emitted. | Stays with duration below threshold | INV-5 |
| P-5 | Increasing the threshold never increases the number of dwell events or `prolonged_presence` incidents. | Same sequence, two thresholds `t1 <= t2` | INV-12 |
| P-6 | Running the event pipeline twice on the same detections and config yields identical events (ignoring IDs). | Random scripted detections | INV-11 |
| P-7 | Event sequence numbers are `1..N`, and ordering by sequence equals ordering by the documented sort key. | Random multi-track scripts | INV-2 |
| P-8 | Point-in-polygon is invariant under translating or uniformly scaling both the point and the polygon (within float tolerance), for points not within 1e-9 of the boundary. | Convex and concave valid polygons, points | Geometry |
| P-9 | Normalized-to-pixel-to-normalized conversion round-trips within 1e-9 for any resolution. Frontend: video-pixel to display-pixel round-trips with letterboxing for any container size. | Resolutions, container sizes, points | Geometry |
| P-10 | The grounding validator rejects any output that contains an event ID, track number, time, or frame number not in `allowed_references`, and accepts outputs that only use allowed references. | Random allowed sets; random outputs built from allowed and disallowed tokens | Agent safety |
| P-11 | The grounding validator rejects any text containing a prohibited term, in any letter case, at any position. | Random text with injected terms | Agent safety |
| P-12 | Every contract model round-trips: `Model.model_validate_json(m.model_dump_json()) == m`. | Hypothesis `from_type` / builds strategies | Contracts |
| P-13 | Priority is monotonic in `measured_seconds` for a fixed threshold (never decreases as dwell grows). | Thresholds, two measured values | Policy |
| P-14 | Every evidence frame and timeline timestamp in a generated report exists among the incident's events or frames. | Random incidents from scripted runs | INV-9, INV-10 |

## 5. Integration tests

| Test | Checks |
| --- | --- |
| Create session and upload | 201 responses, file stored under the server-generated path, metadata correct for a tiny fixture MP4 (generated with OpenCV at test setup, about 2 s). |
| Reject bad uploads | 413, 415, 422 cases with correct problem types; session remains usable. |
| Zones | PUT replaces, invalid polygon returns `zone-invalid`, session becomes `ready`. |
| Analyze with FakeDetector | Run moves `queued` -> `processing` -> `investigating` -> `completed`; events and incident created; status endpoint progress reaches 100%. |
| Incremental events | `after_sequence` returns only newer events with no duplicates across polls. |
| Agent workflow with StubClient | Four findings in order; priority set; report available; incident `awaiting_human_review`. |
| LLM fallback | Stub returns ungrounded output twice; finding uses `template_fallback`; incident still completes. |
| Agent failure | Stub raises in Behavior; incident becomes `analysis_incomplete`; other findings stored. |
| Cancel | Cancel mid-run; status `cancelled`; partial events kept; open incident closed and investigated. |
| Crash recovery | Simulate stale heartbeat; sweeper marks job and run `failed`. |
| Review | Acknowledge, dismiss without reason (422), dismiss with reason, annotate; review on `analyzing` incident returns 409. |
| Frames | Sampled frame returns JPEG; unsampled frame returns 404; annotated frame is cached. |
| Delete | Session directory and all rows removed; subsequent GET returns 404. |
| No images to LLM | Assert that every context sent to the stub contains no bytes, base64 image data, or file paths (PROH-8). |

## 6. Scenario tests

Each scenario has a scripted version (FakeDetector) that runs on every merge, and, where footage exists, a real-video version marked `slow`. Expected results are exact for scripted runs. For real-video runs, timestamps are checked within plus or minus 1.0 s, and incident counts and priorities exactly.

Default config unless stated: sampling 5 fps, confidence 0.40, one zone, dwell threshold 30 s, `alert_on_entry = false`.

| ID | Scenario | Expected events | Expected incidents |
| --- | --- | --- | --- |
| S-1 | Person walks through the scene, never touching the zone | `track_started`, `track_ended` | None |
| S-2 | Person enters the zone and leaves after 5 s | entry, exit (`dwell_seconds` about 5) | None |
| S-3 | Person enters at 19 s, stays until 62 s | entry 19.0, dwell 49.0, exit 62.0 | 1, `prolonged_presence`, `medium` (P-2) |
| S-3b | Same as S-3 with threshold 60 s | entry, exit | None |
| S-3c | Same as S-3 with threshold 20 s | entry 19.0, dwell 39.0, exit 62.0 | 1, `high` (P-1, 43 >= 40) |
| S-4 | Same as S-2 with `alert_on_entry = true` | entry, exit | 1, `restricted_entry`, `low` (P-3) |
| S-5 | Person stands on the zone boundary, anchor flickering in and out every frame | No zone events (debounce) or a single stay; never alternating entry/exit pairs per frame | At most 1 |
| S-6 | Person enters, is occluded for 3 s (track lost), reappears with a new track ID | First track: entry, exit (`track_lost`); second track: its own entry | Depends on durations; Vision finding reports the gap; Investigator lists track fragmentation as an uncertainty |
| S-7 | Video ends while the person is still in the zone beyond threshold | entry, dwell, exit (`video_end`) | 1, uncertainty "actual exit time is unknown" |
| S-8 | Two people in the zone at overlapping times | Separate events per track | One incident per qualifying track |
| S-9 | Corrupted file upload | none | Upload rejected with `video-invalid` |
| S-10 | Animal crossing the zone (stretch, only with animal detection) | No person events when only `person` is enabled | None |

S-3, S-3b, and S-3c together demonstrate that configuration changes the outcome, which is also part of the demo.

## 7. Frontend tests

| Area | Tests |
| --- | --- |
| Coordinate transforms | fast-check P-9; letterboxing for wide and tall videos. |
| Overlay frame lookup | Binary search picks the latest sampled frame at or before `currentTime`; stale-frame cutoff. |
| Zone editor | Adding, moving, and removing points; closing the polygon; rejecting fewer than 3 points before save. |
| Provenance labels | Observed, AI interpretation, AI interpretation (template), and Human decision render with distinct labels. |
| Review controls | Dismiss requires a reason; buttons disabled for non-reviewable statuses. |
| API boundary | Zod schemas reject malformed responses and the UI shows an error state. |
| End-to-end (Playwright) | Create session, upload the demo clip, apply the warehouse preset, run, wait for the incident, open it, acknowledge it. |

## 8. Automation with Kiro hooks

Planned hooks (defined during Phase 1 and documented only once they exist):

| Hook | Trigger | Action |
| --- | --- | --- |
| Backend tests | Save of `backend/**/*.py` | `python -m pytest -m "not slow and not llm" -q` |
| Frontend checks | Save of `frontend/**/*.{ts,tsx}` | `npm run lint` and `npm run typecheck` |
| Contract sync | Save of `backend/src/models/**` | Regenerate OpenAPI and TypeScript types; fail if the frontend no longer type-checks |

## 9. Definition of done for a task

- Unit tests for new logic, and a property test where an invariant applies.
- Relevant scenario tests still pass.
- pylint, ESLint, and `tsc` pass.
- Contracts changed? `schema_version` reviewed and [DATA_CONTRACTS.md](../technical/DATA_CONTRACTS.md) updated.
- No prohibited capability or language introduced ([SAFETY_AND_PRIVACY.md](SAFETY_AND_PRIVACY.md)).

## 10. Additions in version 0.2

### 10.1 New test doubles

| Double | Replaces | Behavior |
| --- | --- | --- |
| `FakeRedactor` | Face and plate detectors | Takes scripted boxes per frame, applies the real pixelation, returns a real `RedactedFrame`. Can be scripted to raise. |
| `FakeDetector` (multi-group) | Detector bank | Script entries carry `object_group`, `class_name`, `confidence`, box. Lets scenario tests describe a smoke region or a hazard label without footage. |
| `FakeLiveSource` | `RtspVideoSource` | Yields scripted frames with scripted gaps, drops, and disconnects, under a fake clock. |
| `StubVisionClient` | Vision-language client | Scripted verdicts, including invalid JSON, prohibited terms, identity terms, timeouts, and slow responses. |
| Local webhook receiver | Operator webhook | A test HTTP server that records requests. |
| Local RTSP simulator (optional, `slow`) | A camera | MediaMTX and FFmpeg loop a synthetic clip. |

### 10.2 Additional unit and integration tests

| Area | Cases |
| --- | --- |
| Redaction | Pixels inside scripted boxes are pixelated, outside unchanged. Padding applied. Hold frames keep a box for N frames. Plate fallback blurs the lower vehicle band. Redaction raising drops the frame and counts it. More than 5% failures fails the run. Storage, API, and vision client reject non-`RedactedFrame` input. |
| Leak check | After a scripted run, every JPEG on disk and every API image response was produced by the redactor (checked by a marker the redactor embeds in test mode). |
| Detector bank | Unavailable adapter reported by `/api/detectors`. Schedules respected (an adapter with `every_n_frames = 5` runs on frames 0, 5, 10). Class-wise NMS merges duplicates. Boxes scaled to source pixels. |
| Class registry | Unknown `class_name` for a group is rejected. Faces and plates cannot be created as detections. |
| Confirmation | A candidate needs k of m frames. A single-frame spike creates nothing. Clearing after `clear_after_seconds`. |
| Association | Hazard label at least 60% inside a host gets `attached_to`. Below 60% does not. Highest share wins. Weapon-like candidate overlapping a person box records `overlaps_track_id`. |
| Policy v2 | Every row P-1 to P-11, including the boundary between P-1 and P-2, and that `not_confirmed` yields `low` and never dismisses. |
| Verification | Crop re-detect verdicts. VLM validation failure retries once then stores `unavailable`. Rate limit enforced. Cache hit within `reverify_interval_seconds`. Disagreement between methods gives `inconclusive`. A verdict never changes an incident status. |
| Alerts | Created when an incident opens at medium or higher. Updated after verification. Text equals the fixed template. Webhook off by default. With webhook on, exactly one POST with the template text and nothing else. Acknowledging an alert does not change the incident status. |
| Sources | Create without authorization returns 422. Responses never contain credentials. URL stored encrypted (database value is not the plain URL). Delete with an active run returns 409. |
| Live | Reader keeps only the latest frame. Slow consumer drops frames and delay stays bounded. Reconnect backoff sequence. Source status transitions. Stop request ends the run and closes incidents. Retention sweep deletes old live data only. |
| Auth | Endpoints return 401 without the cookie when a token is configured. Login with the wrong token fails without hints. Live start returns `live-disabled` when token or secret key is missing. |
| Import boundaries | `events/`, `zones/`, `incidents/`, `perception/`, `alerts/templates` import neither `llm/`, `verification/` clients, `openai`, `requests`, `httpx`, `cv2`, nor `sqlalchemy`. |

### 10.3 Additional property tests

| ID | Property | Invariant |
| --- | --- | --- |
| P-15 | Pixelation changes only pixels inside padded boxes, and output shape equals input shape | INV-13 |
| P-16 | For any sequence of detections, a candidate exists only after at least k hits in some window of m frames | Confirmation |
| P-17 | For random host and label boxes, `attached_to` is set iff the inside share is at least 0.6, and it names the host with the highest share | Association |
| P-18 | Policy v2 is total (every rule and verdict combination yields a priority) and a `not_confirmed` verdict never yields a priority above that of `inconclusive` | INV-18, INV-19 |
| P-19 | With a consumer slower than the producer, the number of frames waiting never exceeds 1 and the age of processed frames stays below the limit | Live |
| P-20 | The alert message for any combination of level, label, camera, time, and verdict equals the template output and contains no prohibited term | INV-16 |

### 10.4 Additional scenario tests

Scripted versions run on every merge. Real-footage versions are marked `slow` and use inert props, licensed clips, or are skipped when no footage exists.

| ID | Scenario | Expected |
| --- | --- | --- |
| S-11 | A dog crosses a zone that lists `animal` | `candidate_detected` (animal), one `animal_presence` incident, priority `low` (P-11) |
| S-12 | Firearm-like candidate for 6 consecutive frames; stub VLM returns `confirmed`; detector confidence 0.7 | One incident, priority `high` (P-4), urgent alert with "Automated check: confirmed" |
| S-13 | Same candidate for 1 frame in 5 | No candidate, no incident |
| S-14 | Same candidate, stub VLM returns `inconclusive` | Priority `medium` (P-5), notice alert |
| S-15 | Same candidate, stub VLM returns invalid output twice | Verification `unavailable`, priority `medium`, alert still created |
| S-16 | Smoke-like region persists for 5 s; no VLM | `fire_or_smoke` incident, priority `medium` (P-8) |
| S-17 | Radioactive label inside a drum box | `hazard_label` incident, `attached_to` drum, priority `medium` (P-9) |
| S-18 | Flammable label with no host box | `attached_to` null, priority `low` (P-10) |
| S-19 | Redaction raises on 2 of 100 frames | Those frames dropped and counted, run completes. On 10 of 100 the run fails. |
| S-20 | Live source drops for 12 s then returns | Status `degraded` then `offline` then `online`. Run continues. No frames stored during the gap. |
| S-21 | Live analysis slower than the camera | Frames dropped, frame age bounded, no growing delay |
| S-22 | Webhook configured, urgent alert | Exactly one POST with the template text |
| S-23 | Person in a restricted zone, plates and faces present in the clip | Incident as in S-3. Every stored image has faces and plates blurred. |

### 10.5 Model evaluation (not unit tests)

Measured in `ml/eval/` and published in the README and model cards:

- Per class: precision and recall at the chosen threshold on held-out images, plus false alarms per hour on the team's negative clips.
- Redaction: recall by face size and plate distance on the labeled set (PRIVACY_REDACTION section 7).
- Performance: milliseconds per frame per adapter on the demo laptop (benchmark script).
- A class without measured metrics is shown as unavailable.

### 10.6 Definition of done additions

- Any code path that writes, serves, or sends an image has a test proving it needs a `RedactedFrame`.
- Any new alert or title text has a snapshot test and a prohibited-term test.
- Any new detector adapter has a `FakeDetector` scenario test and a documented evaluation.

### 10.7 Phase 6 to 8 additions (what exists in `backend/tests/`)

- **Verification and alerts** (`integration/test_phase6_verification.py`, `unit/test_phase6_logic.py`): S-12, S-14, S-15 and S-22 with `StubVisionClient` and a local webhook receiver; alert template snapshots with a prohibited-term check (P-20); the verdict merge table; the rate limiter and answer cache; INV-17 (raw arrays rejected by crops and the vision client); INV-19 (a verdict never dismisses an incident or drops a priority below low); acknowledging an alert leaves the incident untouched.
- **Live and access** (`integration/test_phase7_live.py`, `unit/test_phase7_logic.py`): the `live-disabled` gate, the signed cookie, sources (authorization, encrypted storage, masked URLs, INV-20, `source-in-use`), a scripted live run through the real pipeline for S-20 (the stream drops and returns) and S-21 (analysis slower than the camera), P-19 (backlog never above one frame, bounded frame age), the pre-roll rule (no frames stored without an open incident) and retention (only old live runs are deleted).
- **Logging** (`unit/test_logging.py`): one JSON object per line with `session_id`, `run_id`, `incident_id`; credentials in URLs and `key=value` secrets are scrubbed, including inside exception text (NFR-12).
- **Offline** (`integration/test_phase8_offline.py`): with the text model, the vision model, live mode and the webhook off, a candidate goes through pipeline, verification, investigation, alert and report without one non-loopback connection.
- **Redaction settings** (`unit/test_phase8_redaction.py`): default width and score, range checks, plumbing through the factory, and no setting that turns redaction off.
- **Real footage, `slow`** (`integration/test_phase8_real_footage.py`): needs `MMSS_TEST_CLIP`. Two identical real runs (NFR-4); counts and priorities equal the golden file and timestamps stay within 1.0 s; every face visible in the 1280 px output lies inside a blurred area. Golden values belong to one clip (SHA-256 in the golden file); set `MMSS_UPDATE_GOLDEN=1` to rewrite them after an intended change.
- **Determinism over the API** (done by hand, not a committed test): ten consecutive runs of the crowd clip in the Docker stack with the text and vision models off gave 193 events and 17 incidents every time, with identical event sequences, incident titles, priorities and times, all incidents in `awaiting_human_review` with complete findings and a report.

Commands: `python -m pytest -q` (default, excludes `slow` and `llm`; 325 tests at the end of Phase 8), `python -m pytest -m slow tests/integration/test_phase8_real_footage.py` (about 2 minutes).
