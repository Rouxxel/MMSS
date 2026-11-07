# MMSS Testing Strategy

| Field | Value |
| --- | --- |
| Document version | 0.1 (draft) |
| Last updated | 2026-11-07 |
| Related | [DATA_CONTRACTS.md](../technical/DATA_CONTRACTS.md) section 4 (invariants), [DEMO_SCENARIOS.md](../product/DEMO_SCENARIOS.md), [AGENTS.md](../../AGENTS.md) |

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
cd backend;  uv run pytest -m "not slow and not llm"
cd backend;  uv run pytest -m slow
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
| Backend tests | Save of `backend/**/*.py` | `uv run pytest -m "not slow and not llm" -q` |
| Frontend checks | Save of `frontend/**/*.{ts,tsx}` | `npm run lint` and `npm run typecheck` |
| Contract sync | Save of `backend/app/schemas/**` | Regenerate OpenAPI and TypeScript types; fail if the frontend no longer type-checks |

## 9. Definition of done for a task

- Unit tests for new logic, and a property test where an invariant applies.
- Relevant scenario tests still pass.
- Ruff, mypy (strict modules), ESLint, and `tsc` pass.
- Contracts changed? `schema_version` reviewed and [DATA_CONTRACTS.md](../technical/DATA_CONTRACTS.md) updated.
- No prohibited capability or language introduced ([SAFETY_AND_PRIVACY.md](SAFETY_AND_PRIVACY.md)).