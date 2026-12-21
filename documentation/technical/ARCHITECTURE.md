# MMSS Architecture

| Field | Value |
| --- | --- |
| Document version | 0.2 (draft) |
| Last updated | 2026-11-24 |
| Related | [TECH_STACK.md](TECH_STACK.md), [DATA_CONTRACTS.md](DATA_CONTRACTS.md), [API.md](API.md), [RUNTIME_AGENTS.md](RUNTIME_AGENTS.md), [DETECTION_PIPELINE.md](DETECTION_PIPELINE.md), [LIVE_SOURCES.md](LIVE_SOURCES.md), [PRIVACY_REDACTION.md](../quality/PRIVACY_REDACTION.md) |

---

## 1. Architectural principles

1. **Privacy before storage.** Every frame is redacted (faces and plates blurred) before it can be stored, served, or sent. Only `RedactedFrame` values can be stored, served, or sent. The in-memory `general` detector reads the raw frame once and outputs boxes only.
2. **Separate ingestion from analysis.** Everything downstream of the `VideoSource` interface works on frames with timestamps. Files and live cameras are two implementations of the same interface.
3. **Deterministic core, probabilistic edge.** Detection runs trained models, but everything after the boxes (tracking, confirmation, zone checks, events, incident rules, priority, alerts, timelines) is deterministic code. Language models only describe, verify, or explain, and their output is validated before use.
4. **Cheap first, expensive last.** Local detectors run on every sampled frame. Second-opinion detectors run for new candidates, and once per zone incident as a display-only check. Vision-language models run only for new candidates. Text models run once per incident. See [DETECTION_PIPELINE.md](DETECTION_PIPELINE.md).
5. **Contracts at every boundary.** Components exchange Pydantic models. Agents receive and return typed objects, never free-form strings.
6. **Long work runs outside the API.** Video analysis, live runs, verification, and agent workflows run in the worker. The API only reads and writes the database and files.
7. **Least context for agents.** Each agent receives only the events, rules, and quality notes it needs.
8. **Everything traceable.** Each event, incident, verification, alert, finding, and report links back to a run and its configuration snapshot.
9. **Humans decide.** The system raises alerts to the operator and records decisions. It does not act on other people.

## 2. System context

```mermaid
flowchart LR
    U[Operator / Scenario author] -->|Browser| WEB[MMSS Web UI<br/>Next.js]
    WEB -->|REST /api/*| API[MMSS API<br/>FastAPI]
    API --> DB[(PostgreSQL)]
    API --> FS[(Local data volume)]
    WK[MMSS Worker<br/>Python] --> DB
    WK --> FS
    CAM[Authorized cameras<br/>RTSP / MJPEG] -->|raw frames, memory only| WK
    WK -->|structured text only| LLM[Text LLM<br/>optional]
    WK -->|redacted crops only| VLM[Vision-language model<br/>optional, off by default]
    WK -->|one message| HOOK[Operator webhook<br/>optional]
```

Rules for what crosses the boundary:

- Raw frames exist only in worker memory.
- The text LLM gets structured text. The vision-language model gets redacted crops. The webhook gets one templated message. Nothing else leaves the machine.
- With the model flags off and no webhook, nothing leaves the machine.

## 3. Containers

| Container | Responsibility | Talks to |
| --- | --- | --- |
| `web` | Renders the dashboard, simulator, live view, incident center, alerts, and investigation view. Proxies `/api/*` to `api`. | `api` |
| `api` | REST endpoints, upload handling, validation, video streaming, redacted frame serving, queueing jobs, recording reviews, alerts, deletion, source management. | `db`, data volume |
| `worker` | Claims jobs. Runs the file pipeline, live runs, verification, and the agent workflow. Writes detections, events, incidents, verifications, alerts, findings, reports, and evidence images. | `db`, data volume, cameras, models |
| `db` | Persistent state and the job queue. | |
| Data volume | Redacted session videos (the raw upload only until it is prepared), redacted frames, evidence, crops, reports. | |
| Dev only: `rtsp-sim`, `rtsp-sim-feed` (compose profile `rtsp-sim`) | Local RTSP server, and an ffmpeg container that loops a test clip into it, for testing live mode without a camera. | `worker` |

## 4. Backend components

The backend extends the existing template. Layout is a hybrid: the template's `src/` tree and `config_file.json` routing, with one router file per resource.

```text
backend/
  main.py  worker.py  requirements.txt  requirements-dev.txt  alembic.ini
  scripts/                 export_openapi.py, benchmark_detector.py, benchmark_redaction.py, download_weights.py,
                           evaluate_llm.py, scan_stored_frames.py
  config/                  detector_bank.json
  src/
    api_endpoints/root_endpoint.py
    api_endpoints/routers/<resource>_router.py      sessions, video, zones, runs, detections, events,
                                                    incidents, reviews, reports, frames, sources, live,
                                                    alerts, detectors, auth, stats, system, scenarios, health
    core_specs/configuration/                       config_file.json, settings.py
    models/                 Pydantic contracts and enums, class registry
    resources/db/           SQLAlchemy models, Alembic migrations
    resources/storage/      file layout, path safety, deletion, retention sweep
    services/               business logic called by routers
    video/                  VideoSource protocol, FileVideoSource, SyntheticVideoSource, sampling step,
                            probe, live capture (LatestFrameReader, LiveSource, FakeCapture, FileLoopCapture)
    sources/                secrets.py: camera URL encryption and masking (live capture is in video/live.py,
                            source health is derived in services/sources_service.py and services/live_service.py)
    auth/                   access token gate and signed cookie
    pipeline/               run_analysis.py: the per-run pipeline loop used by analyze_run and live_run
    redaction/              RedactedFrame type, Redactor, face and plate detectors, pixelation
    perception/             Detector and Tracker protocols, detector bank, RF-DETR adapters, FakeDetector,
                            ByteTrack adapter, PassthroughTracker, temporal confirmation, association
                            (hazard to host, weapon overlap). confirmation.py and association.py are pure.
    zones/                  polygon validation, transforms, anchor point, point-in-polygon        pure
    events/                 engine.py: zone state machine, track lifecycle, candidate events, emitter  pure
    incidents/              rule evaluation, policy-v2 priority, dedup, closure                   pure
    verification/           crop re-detect, VisionClient (VLM), StubVisionClient, answer validation
    alerts/                 templates.py: fixed alert text                                         pure
                            (the dispatcher and webhook sender are in services/alerts_service.py)
    jobs/                   job table access: enqueue, claim, heartbeat, finish, cancel, stale sweep
    orchestration/          incident workflows, context builders, run finalization
    agents/                 Vision, Behavior, Risk, Investigator; templates; prompts. The Visual Verification
                            agent is verification/service.py.
    llm/                    LLMClient protocol, OpenAI-compatible client, StubClient, grounding validator
    investigation/          timeline builder, evidence selection, report builder, Markdown renderer, run comparison
    utils/                  template utilities + problem_details.py, ids.py, route_config.py, limiter.py, log_context.py
  tests/                    unit/ property/ integration/ fixtures/
ml/                         datasets manifest, training scripts, evaluation, model cards (no weights)
```

Dependency rule: `api` and `worker` depend on everything below them. `events`, `zones`, `incidents`, `perception` (confirmation and association only, not the detector adapters), `alerts` templates, and `investigation` are pure Python with no I/O so they can be property-tested. They never import `llm/`, `verification/` clients, or network libraries. `agents` depend on `llm` only through the `LLMClient` protocol. Image-handling modules accept `RedactedFrame` only (section 6).

## 5. Perception pipeline

The pipeline runs once per sampled frame in the worker. Detailed behavior of each stage is in [DETECTION_PIPELINE.md](DETECTION_PIPELINE.md).

```mermaid
flowchart TD
    A[Job claimed: analyze_run or live_run] --> B[Open VideoSource]
    B --> C[Sampler<br/>every Nth frame, or latest live frame]
    C --> R[Redactor<br/>faces and plates, fail-closed]
    R -->|RedactedFrame| D[Save JPEG]
    R --> E[Downscale for inference]
    E --> F[Detector bank<br/>general, weapons, hazards, signs]
    F --> G[Confidence filter and merge]
    G --> H[Per-group trackers]
    H --> I[Persist detections]
    H --> J[Track lifecycle]
    H --> K[Zone state machine<br/>per track x zone]
    H --> N[Temporal confirmation<br/>candidates]
    N --> AS[Association<br/>host objects, overlaps]
    J --> L[Event emitter<br/>hold-back, sequence numbers]
    K --> L
    AS --> L
    L --> M[Persist events]
    L --> O[Incident rules]
    O -->|rule fired| P[Open incident<br/>enqueue verify_incident]
    O -->|sequence closed| Q[Enqueue investigate_incident]
    C -->|every 10 frames| S[Update progress or live status]
```

### 5.1 Stages

| Stage | Input | Output | Notes |
| --- | --- | --- | --- |
| Video source | File path or camera URL | Iterator of `(frame_number, timestamp_seconds, image)` | `FileVideoSource` and `RtspVideoSource` implement the same protocol. |
| Sampler | Source frames, `sampling_fps` | Every `round(source_fps / sampling_fps)`-th frame (file), or the latest frame at each tick (live) | Step is at least 1. Frame 0 is always sampled in file mode. |
| Redactor | Raw frame | `RedactedFrame` | Blurs faces and plates. Failure drops the frame. |
| Frame store | `RedactedFrame` | JPEG at `runs/{run_id}/frames/{frame_number}.jpg` | Max width 1280, quality 80. In live mode a frame is written only while an incident is open, plus the in-memory pre-roll when it opens. |
| Detector bank | Downscaled `RedactedFrame` (the `general` adapter reads the raw frame in memory) | Detections: group, class, confidence, box in source pixels | Adapters run on their schedules. Boxes are scaled back to source resolution. |
| Trackers | Detections per frame and group | Detections with `track_id` | One tracker instance per moving group. Frame rate parameter = `sampling_fps`. |
| Confirmation | Tracked detections | Confirmed candidates | k of m frames. See DETECTION_PIPELINE section 5. |
| Association | Confirmed candidates, hosts, people | `attached_to`, `overlaps_track_id` | Spatial facts only. |
| Track lifecycle | Tracked detections | `track_started`, `track_ended` | A track ends when unseen for `track_lost_timeout_seconds` (default 2.0) or at end of video. |
| Zone state machine | Anchor point per track, zones | `zone_entry`, `zone_exit`, `zone_dwell_threshold_exceeded` | See 5.2. |
| Event emitter | Candidate events | Events with run-scoped `sequence` | Hold-back buffer releases events in sort order (section 5.4). |
| Incident rules | Released events | Incident open and close actions | See 5.3. |

### 5.2 Zone state machine

Each `(track_id, zone_id)` pair has its own state machine. By default zones apply to the `person` group. A zone can list other groups (for example `animal`).

```mermaid
stateDiagram-v2
    [*] --> Outside
    Outside --> EnteringPending: anchor inside
    EnteringPending --> Outside: anchor outside
    EnteringPending --> Inside: inside for entry_confirm_frames<br/>emit zone_entry at first inside frame
    Inside --> ExitingPending: anchor outside
    ExitingPending --> Inside: anchor inside
    ExitingPending --> Outside: outside for exit_confirm_frames<br/>emit zone_exit at first outside frame
    Inside --> Inside: dwell >= threshold and not yet emitted<br/>emit zone_dwell_threshold_exceeded
    Inside --> Outside: track lost or video end<br/>emit zone_exit (reason track_lost / video_end)
```

Definitions:

- **Anchor point:** bottom-center of the bounding box, `((x1 + x2) / 2, y2)`, normalized by frame width and height.
- **Inside:** anchor point is inside the polygon or on its boundary (Shapely `covers`).
- **Entry timestamp:** timestamp of the first frame of the confirmed inside run, not the confirmation frame.
- **Stay duration:** `exit_timestamp - entry_timestamp`.
- **Dwell event:** emitted once per stay, at the first sampled frame where dwell is greater than or equal to the threshold while the state is `Inside`. If the threshold is crossed while `ExitingPending`, hold the event: emit it with its own timestamp if the track returns inside, or if the exit is confirmed at a timestamp not earlier than the held one. Otherwise drop it (the stay was shorter than the threshold).
- Defaults: `entry_confirm_frames = 2`, `exit_confirm_frames = 2`.
- **Unobserved frames:** a frame where the track is not seen neither confirms nor breaks a pending entry or exit run. The lifecycle (`track_lost_timeout_seconds`) decides when the track is lost.
- **Dwell crossed during an exit (gap G-2, resolved):** if the threshold is reached while the machine is `ExitingPending`, the dwell event is held. It is emitted if the track returns to `Inside`, or if the exit is confirmed at a time not earlier than the held time (the dwell time then equals the exit time and sorts before the exit). Otherwise it is dropped, because the stay ended before the threshold.
- **Event numbering (gap G-1, resolved):** entries, exits and lost-track exits are discovered after the frames they refer to. The emitter holds events back and releases an event only when its timestamp is strictly below a watermark: the minimum of the current frame time, the start of every pending entry or exit run, and the last-seen time of every track that is unseen but not yet declared lost. Sequence numbers are assigned at release, in the order `(timestamp, event type order, track_id, zone_id)`, so `sequence` order equals sort order (INV-2) and `after_sequence` polling never misses a late event. Events appear about one sampled frame late. At the end of the run everything is released.
- **Anonymous track IDs:** the tracker never reuses an ID within a run. IDs from the per-group trackers are mapped to run-wide sequential numbers (1, 2, 3, ...).
- **Candidate events (B5):** a candidate (weapon-like object, fire, smoke, hazard label, animal) is confirmed when it was seen in `k` of the last `m` evaluated frames (defaults 3 of 5). `candidate_detected` is stamped with the frame that reached `k`; `candidate_cleared` is stamped with the last time the candidate was seen, after it was absent for `clear_after_seconds` (or at the end of the run, reason `run_ended`). They go through the same hold-back emitter, and the watermark also covers the last-seen time of every confirmed candidate that is not seen now.
- **Scheduled detectors:** a group is counted only on the sampled frames where its detector ran (`every_n_frames`). A sign detector that runs every 25 frames is therefore confirmed after three of its own runs and is not cleared between runs. The candidate key is `group:track_id` for moving groups and `group:class:cell` (the normalized center on a 20 by 20 grid) for static ones.
- **Association:** a hazard label is attached to the host object it sits on when at least 60% of the label is inside the host (the largest share wins). A weapon-like candidate records `overlaps_track_id` when its box overlaps a person box. Both are position facts. Reports say "overlapping the box of anonymous track #N", never "held by" or "carried by".

### 5.3 Incident rules

| Rule | Opens an incident when | Sequence closes when |
| --- | --- | --- |
| `prolonged_presence` | `zone_dwell_threshold_exceeded` is emitted for a zone with a dwell threshold | Matching `zone_exit` is emitted |
| `restricted_entry` | `zone_entry` is emitted for a zone with `alert_on_entry = true` | Matching `zone_exit` is emitted |
| `weapon_candidate` | `candidate_detected` for group `firearm_candidate`, `bladed_candidate`, or `blunt_candidate` | `candidate_cleared`, or the run ends |
| `fire_or_smoke` | `candidate_detected` for group `fire` or `smoke` | `candidate_cleared`, or the run ends |
| `hazard_label` | `candidate_detected` for group `hazard_label` | `candidate_cleared`, or the run ends |
| `animal_presence` | `candidate_detected` for group `animal` (inside a zone if the zone lists `animal`) | `candidate_cleared`, or the run ends |

- **Deduplication key:** `(run_id, rule_id, subject_key, start_event_id)` where `subject_key` is `zone_id:track_id` for zone rules, and the candidate key (`group:track_id` for moving groups, `group:class:cell` for static ones, see section 5.2) for candidate rules. A unique database constraint enforces it.
- If both zone rules apply to the same stay, one incident is created and both rules are listed as triggered. It is upgraded from `restricted_entry` to `prolonged_presence` when the dwell event arrives.
- When an incident opens, a `verify_incident` job runs (fast path) and an alert is created if the provisional priority is medium or higher.
- When the sequence closes, the incident moves to `pending_analysis` and an `investigate_incident` job is enqueued.
- Priority comes from policy `policy-v2` ([DETECTION_PIPELINE.md](DETECTION_PIPELINE.md) section 8).

### 5.4 Event numbering

Entries, exits, and track-lost exits are confirmed a few frames after their timestamp. If events were numbered when discovered, `sequence` order would disagree with time order and `after_sequence` polling would see events appear out of order. The emitter holds events in a buffer and releases them in sort order once a watermark passes.

- Sort key: `(timestamp, event type order, track_id, zone_id)`.
- Watermark: the minimum of the current frame time, the start time of any pending run in any state machine, and the last-seen time of any track that is unseen but not yet declared lost.
- Release events with timestamp below the watermark. Release everything when the run ends.
- Sequence numbers are assigned at release. Incident rules run on released events.
- Cost: events appear about one sampled frame late.

Event type order at equal timestamps: `track_started`, `candidate_detected`, `zone_entry`, `zone_dwell_threshold_exceeded`, `zone_exit`, `candidate_cleared`, `track_ended`.

## 6. Redaction boundary

```text
raw frame (memory) -> Redactor.apply() -> RedactedFrame -> everything else
```

- `RedactedFrame` is created only by `Redactor.apply()`.
- Frame store, evidence writer, API frame endpoints, live view, crop writer, and the vision client accept `RedactedFrame` only.
- A frame that failed redaction is dropped and counted. No fallback path exists.
- The stored video is inside the boundary too. An upload is kept only as `original.upload` until its `prepare_video` job has redacted every frame into `redacted.webm` (WebM/VP8); the raw upload is then deleted, on success and on failure. Streaming, analysis, frame previews and evidence read only `redacted.webm`, and runs and streaming answer `409 video-not-ready` until the video is `ready`.
- Details: [PRIVACY_REDACTION.md](../quality/PRIVACY_REDACTION.md).

## 7. Time model

- **Video timestamp** (`video_timestamp_seconds`, float) is the single time axis for detections, events, incidents, and reports.
- File mode, source of truth per frame:
  1. `CAP_PROP_POS_MSEC / 1000` if the probe step found it monotonic and consistent with frame rate on the first 100 frames.
  2. Otherwise `frame_number / fps`.
  The method used is stored as `video.timestamp_source` (`container` or `computed`).
- Live mode: seconds since the run started, from a monotonic clock. Each frame and event also has `captured_at` (UTC wall clock).
- Display format is `mm:ss.s` (or `h:mm:ss.s` for long runs). Wall-clock time is always labeled.
- If the session has an optional `simulated_start_time` (file mode), the UI can show simulated wall-clock time. It is always labeled "simulated".
- Agents never compute or format timestamps themselves. They receive formatted timestamps and may only repeat them.

## 8. Agent workflow (orchestrator)

The orchestrator is deterministic Python, not an LLM. Details of each agent are in [RUNTIME_AGENTS.md](RUNTIME_AGENTS.md).

### 8.1 Full path: `investigate_incident` (when the sequence closes)

```mermaid
sequenceDiagram
    participant W as Worker (investigate_incident job)
    participant O as Orchestrator
    participant V as Vision Analysis Agent
    participant B as Behavior Analysis Agent
    participant R as Safety & Risk Agent
    participant I as Incident Investigator
    participant DB as Database

    W->>O: run(incident_id)
    O->>DB: load incident, events, verification, detections summary, rules
    O->>O: validate inputs, set status analyzing
    O->>V: VisionContext (tracks, detection stats, gaps)
    V-->>O: AgentFinding (data quality)
    O->>B: BehaviorContext (ordered events, rules, quality notes)
    B-->>O: AgentFinding (sequence explanation)
    O->>R: RiskContext (rule matches, verdict, quality, behavior summary)
    R-->>O: AgentFinding (priority + basis)
    O->>I: InvestigatorContext (events, findings, verification, frame candidates)
    I-->>O: AgentFinding + IncidentReport
    O->>O: validate each output (schema + grounding)
    O->>DB: store findings, report, evidence; set status
```

Vision and Behavior do not depend on each other, but they run sequentially in the MVP.

### 8.2 Fast path: `verify_incident` (when an incident opens)

```mermaid
sequenceDiagram
    participant O as Orchestrator
    participant X as Verifier (crop re-detect)
    participant M as VisionClient (VLM, optional)
    participant P as Policy (policy-v2)
    participant A as Alert dispatcher
    O->>X: redacted crops of the candidate (zone rules: one crop of the entry frame)
    X-->>O: verdict (confirmed / not_confirmed / inconclusive)
    O->>M: same crops, if VLM_ENABLED and rate limit allows (candidate rules only)
    M-->>O: structured description and verdict, validated
    O->>P: rule, verdict, confidence, confirmation count (zone rules: rule and measured time only)
    P-->>O: provisional review priority
    O->>A: create or update alert (fixed template)
    A-->>O: in-app alert, optional webhook result
```

The fast path never waits for the incident to close. Alerts appear within seconds of a confirmed candidate. Zone rules (`prolonged_presence`, `restricted_entry`) get a deterministic second-opinion check of the tracked person on the entry frame. It is stored as one `Verification` for display and traceability only: no VLM call is made, the verdict is not an input to policy-v2 (P-1 to P-3 decide from the rule and measured time), and a failed check is stored as `unavailable` without affecting the incident. They then go to the alert step, whose text is unchanged.

### 8.3 Incident status

```mermaid
stateDiagram-v2
    [*] --> open: rule fired
    open --> pending_analysis: sequence closed
    pending_analysis --> analyzing: job claimed
    analyzing --> awaiting_human_review: all agents completed
    analyzing --> analysis_incomplete: an agent failed
    awaiting_human_review --> acknowledged: operator acknowledges
    awaiting_human_review --> dismissed: operator dismisses
    analysis_incomplete --> acknowledged
    analysis_incomplete --> dismissed
    acknowledged --> dismissed
    dismissed --> acknowledged
```

Annotations do not change status. Incidents in `open`, `pending_analysis` or `analyzing` can be viewed but not reviewed (the API answers `incident-not-reviewable`). An alert can be acknowledged before the incident closes; that records a human decision on the alert only.

## 9. Jobs and the worker

### 9.1 Job types

| Type | Created by | Concurrency | Work |
| --- | --- | --- | --- |
| `analyze_run` | `POST /api/sessions/{id}/analyze` | 1 at a time | File pipeline for one run |
| `live_run` | `POST /api/sessions/{id}/live/start` | `MAX_LIVE_SOURCES` (default 1) | Live pipeline until stopped |
| `verify_incident` | Incident rules when an incident opens | 1 at a time per worker process | Verification, provisional priority, alert |
| `investigate_incident` | Incident rules when a sequence closes | Up to 2 in parallel (two loop threads) | Agent workflow for one incident |
| `prepare_video` | `POST /api/sessions/{id}/video` | 1 at a time | Session-scoped (no run): redacted WebM/VP8 transcode of the upload into `redacted.webm`, sets the video `ready` or `failed`, always deletes the raw upload |

The worker runs one polling thread per job type (two for `investigate_incident`), plus a stale-job sweep thread and a retention thread. Verification and agent work do not block frame processing.

### 9.2 Job lifecycle

- Claim: in one transaction, `SELECT` the oldest `queued` job of the loop's type (`ORDER BY created_at, job_id LIMIT 1 FOR UPDATE SKIP LOCKED`), then set `status='running'`, `locked_at` and `heartbeat_at` to now, `attempts = attempts + 1`, and commit (`backend/src/jobs/queue.py`).
- Heartbeat: the worker updates `heartbeat_at` every 5 seconds.
- Cancellation: the API sets `cancel_requested = true`. The pipeline checks it every sampled frame. A live stop request uses the same flag.
- Crash recovery: on start, and every 30 seconds, the worker marks `running` jobs with `heartbeat_at` older than 60 seconds as `failed`, and their runs or incidents as `failed` or `analysis_incomplete` with an error message. A stale `prepare_video` marks its video `failed` (label `stale`) and deletes the raw upload. Runs are never retried automatically, because a partial run already wrote events. A failed live run leaves the source `offline` until the operator starts it again.
- Retention sweep: daily, deletes live data older than `RETENTION_DAYS`.

### 9.3 Run status

`queued` -> `processing` -> `investigating` (all frames done, incident jobs outstanding) -> `completed` or `completed_with_errors`. Any active state can go to `failed` or `cancelled`. Live runs stay in `processing` (with `mode = live`) until stopped, then move through `investigating` to a final state.

## 10. Storage

### 10.1 File layout

```text
${DATA_DIR}/
  sessions/{session_id}/
    video/original.upload                   simulator mode only, the raw upload; transient, deleted when prepare_video ends
    video/redacted.webm                     simulator mode only, the stored redacted video (WebM/VP8)
    runs/{run_id}/
      frames/{frame_number}.jpg             redacted sampled frames (file mode)
      evidence/{frame_number}_{track_id}.jpg  redacted, annotated evidence frames, written the first time one is requested
```

Candidate crops are never stored: verification works on in-memory crops of redacted frames. The Markdown report is rendered from the stored report when it is requested (`GET /api/incidents/{id}/report?format=markdown`) and is not written to disk.

- Paths are built only from server-generated IDs. User-supplied filenames are stored as metadata and never used in paths.
- Live mode writes no continuous frames. The redacted pre-roll frames are written when an incident opens, and further frames while an incident is open. The latest live frame is kept as one row per live run in `live_frames`.
- Deleting a session deletes `sessions/{session_id}/` and cascades all rows.

### 10.2 Database tables

`sessions`, `videos`, `sources`, `zones`, `analysis_runs`, `frames`, `detections`, `tracks`, `events`, `incidents`, `verifications`, `alerts`, `agent_findings`, `reports`, `reviews`, `jobs`, `live_frames`.

An incident lists its events in the `incidents.event_ids` JSON column. There is no join table.

All child tables reference their parent with `ON DELETE CASCADE`. Entity fields are defined in [DATA_CONTRACTS.md](DATA_CONTRACTS.md).

## 11. Frontend architecture

### 11.1 Routes

| Route | Screen |
| --- | --- |
| `/` | Overview dashboard |
| `/simulations` | Session list |
| `/simulations/new` | Create session |
| `/simulations/[sessionId]` | Workspace (file or live) |
| `/incidents` | Incident Center |
| `/incidents/[incidentId]` | Incident investigation view |
| `/alerts` | Alerts list |
| `/sources` | Camera sources |
| `/timeline` | Event timeline across sessions |
| `/settings` | Read-only system settings |
| `/login` | Access token gate (shown when the token is configured) |

An alert banner is mounted in the app layout, so it appears on every page.

### 11.2 Workspace components

```text
SimulationWorkspace
  SessionHeader            name, camera, location, run selector, status, privacy badge
  VideoStage
    VideoPlayer            file mode: <video> with Range-backed source
    LiveImage              live mode: latest redacted JPEG, server-annotated
    DetectionOverlay       file mode: <canvas> boxes, labels, zone polygons
    ZoneEditor             click-to-add polygon on paused frame
  ClassLegend              groups, colors with labels, toggles
  AnalysisControls         start, cancel (file); start, stop (live); sampling fps, thresholds, progress
  ZoneRulesPanel           alert on entry, dwell threshold, zone groups
  EventTimeline            live list, click to seek, filters
  IncidentStrip            incidents for the current run with status, priority, verification
```

### 11.3 Overlay synchronization (file mode)

1. When a run is selected, the client loads detections in time windows (`from_seconds`, `to_seconds`) around the playhead and prefetches the next window.
2. On each video frame callback, it finds the latest sampled frame with `timestamp <= currentTime` by binary search.
3. If that frame is older than `1.5 / sampling_fps` seconds, it draws nothing, to avoid showing stale boxes.
4. Boxes are scaled from source pixels to displayed pixels, accounting for letterboxing from `object-fit: contain`.

Live mode does not use this. The server draws the annotations on the redacted frame and the client shows the image.

### 11.4 Provenance in the UI

Every block of content carries one of these labels with a distinct style:

| Label | Meaning | Examples |
| --- | --- | --- |
| Observed | Produced by the vision pipeline or deterministic rules | Events, timestamps, measured dwell, rules triggered, detector class and confidence, evidence frames |
| AI interpretation | Produced or worded by a model | Behavior explanation, risk basis text, report summary, vision-language verification description |
| AI interpretation (template) | Template text used in place of a model | Fallback narratives |
| Human decision | Entered by the operator | Acknowledge, dismiss, notes, alert acknowledgment |

A second-opinion detector verdict is labeled Observed (it is a detector output). A vision-language verdict is labeled AI interpretation.

## 12. Error handling

- API errors use RFC 9457 `application/problem+json` with a stable `type` URI per error (see [API.md](API.md)).
- Pipeline errors on a single frame (decode or redaction failure) are logged, counted in `run.frames_failed`, and skipped. If more than 5% of sampled frames fail, the run fails.
- Agent errors never delete partial results. The failed agent's finding is stored with `status = failed` and an error message.
- A failed verification stores `unavailable` and the incident continues.
- The UI shows run and incident errors in place, not only as toasts.

## 13. Security

- Default binding is `127.0.0.1` for `api` and `web`. The README warns not to expose the stack.
- Live mode requires `MMSS_ACCESS_TOKEN` (cookie session) and `MMSS_SECRET_KEY` (encrypts camera URLs). Both come from the environment.
- Uploads are streamed to disk in chunks with a size cap. Content is validated by decoding, not by extension alone.
- File paths are built from server IDs only. Frame and video endpoints check that the requested file belongs to the requested session.
- Camera credentials never appear in API responses or logs.
- Model API keys come from environment variables and are excluded from logs and error responses.
- Prompts contain only structured data. User-entered strings are passed as JSON data fields and never concatenated into instructions.
- Webhook URL comes from the environment, not from the UI, and receives only a fixed-template message.

## 14. Extension points

| Extension | Where it plugs in |
| --- | --- |
| WebRTC sources, more camera protocols | New `VideoSource` implementation |
| More object classes | Class registry plus a detector adapter. Contracts already carry `object_group` and `class_name`. |
| Swap detector family | Replace one adapter and its dependency (see DETECTION_PIPELINE section 9) |
| New rules (abandoned object, crowding) | New rule evaluators in `incidents/` that consume the same events |
| Multiple zones | Already supported by the data model. UI and presets are the remaining work. |
| Run comparison | Runs already store configuration snapshots and deterministic outputs |
| Push updates | Replace polling with SSE fed by Postgres `LISTEN/NOTIFY` |
| Model-requested verification (tool use) | Orchestrator exposes a whitelisted, rate-limited `request_verification` tool to a text agent |
| Multiple live cameras | Raise `MAX_LIVE_SOURCES` and add a worker process |

## 15. Repository structure

```text
MMSS/
  .kiro/
    specs/mmss-backend/  specs/mmss-frontend/     requirements.md, design.md, tasks.md
    steering/                                     product, architecture, coding-standards, ai-safety, event-contracts,
                                                  learnings
    skills/                                       on-demand how-to skills
    hooks/                                        *.json hook definitions
  backend/                                        see section 4
  frontend/
    app/  components/  features/  hooks/  lib/api/  mocks/  e2e/
    package.json  package-lock.json  Dockerfile
  ml/
    datasets/MANIFEST.md  train/  eval/  model_cards/      weights are not committed
  sample-videos/
    README.md                 sources, licenses, consent notes (videos not committed unless licensed)
  scenarios/
    warehouse-demo.json       zone and rule presets
  documentation/              product/ technical/ quality/ plans/
  contracts/openapi.json      generated OpenAPI contract
  docker-compose.yml
  LICENSE
  README.md
```
