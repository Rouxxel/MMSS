# Design: MMSS Backend

## Overview

The backend is a FastAPI API plus a worker process, sharing one PostgreSQL database and one data volume. It extends the template in `backend/` using a hybrid layout: the template's `src/` tree, `config_file.json` routing and rate limits, `log_handler`, and `secure_file_io`, with one router file per resource.

Detailed references (not repeated here):

- Architecture: #[[file:documentation/technical/ARCHITECTURE.md]]
- API: #[[file:documentation/technical/API.md]]
- Contracts and invariants: #[[file:documentation/technical/DATA_CONTRACTS.md]]
- Agents and guardrails: #[[file:documentation/technical/RUNTIME_AGENTS.md]]
- Tests: #[[file:documentation/quality/TESTING_STRATEGY.md]]
- Plan: #[[file:documentation/plans/IMPLEMENTATION_PLAN_BACKEND.md]]

## Layout

```text
backend/
  main.py  worker.py  requirements.txt  requirements-dev.txt  alembic.ini
  scripts/export_openapi.py  scripts/benchmark_detector.py
  src/
    api_endpoints/root_endpoint.py
    api_endpoints/routers/
      health_router.py system_router.py stats_router.py sessions_router.py
      video_router.py zones_router.py scenarios_router.py runs_router.py
      detections_router.py events_router.py incidents_router.py
      reviews_router.py reports_router.py frames_router.py
    core_specs/configuration/config_file.json   endpoints + "mmss" defaults
    core_specs/configuration/settings.py        env vars
    models/          Pydantic contracts and enums
    resources/db/    SQLAlchemy models, engine, alembic/versions
    resources/storage/
    services/        one service per resource
    video/ detection/ tracking/ zones/ events/ incidents/
    orchestration/ agents/ agents/prompts/ llm/ investigation/ jobs/
    utils/           custom_logger, limiter, secure_file_io, validators, problem_details, ids
  tests/unit/ property/ integration/ scenarios/ fixtures/
```

Dependency rules:

- Routers call services. Services call `resources/db`, `resources/storage`, and `jobs`.
- `zones/`, `events/`, `incidents/`, `investigation/` are pure Python. They never import `llm/` or do I/O.
- `agents/` use `llm/` only through the `LLMClient` protocol.
- Both `main.py` and `worker.py` start from `backend/` because `config_loader` uses a relative path.

## Processes

```mermaid
flowchart LR
    WEB[web] -->|/api/*| API[api: main.py]
    API --> DB[(db)]
    API --> FS[(mmss-data)]
    WK[worker: worker.py] --> DB
    WK --> FS
    WK -->|structured text only| LLM[OpenAI-compatible LLM, optional]
```

The worker runs two loops: `analyze_run` (one at a time) and `investigate_incident` (up to two at a time). Jobs are claimed with `FOR UPDATE SKIP LOCKED`, heartbeat every 5 s, and a sweep fails stale jobs after 60 s.

## Pipeline

Per sampled frame: save JPEG, downscale, detect (person only), filter by confidence, scale boxes back, track (ByteTrack, frame rate = `sampling_fps`), persist detections, update track lifecycle and zone state machines, emit and persist events, evaluate incident rules, check the cancel flag, update progress every 10 frames.

### Zone state machine

Per `(track_id, zone_id)`: `Outside`, `EnteringPending`, `Inside`, `ExitingPending`. Anchor is the bottom-center of the box, normalized. Inside means Shapely `covers`. Entry time is the first frame of the confirmed inside run. Dwell keeps counting during `ExitingPending`. Track loss and video end emit `zone_exit` with the matching reason. See ARCHITECTURE section 5.2.

### Incident rules

`prolonged_presence` opens on the dwell event; `restricted_entry` opens on entry when `alert_on_entry` is on. Unique key `(run_id, rule_id, zone_id, track_id, entry_event_id)`. The matching exit sets `pending_analysis` and enqueues `investigate_incident`.

## Agent workflow

```mermaid
sequenceDiagram
    participant O as Orchestrator
    participant V as Vision
    participant B as Behavior
    participant R as Risk
    participant I as Investigator
    O->>V: VisionContext
    V-->>O: AgentFinding (evidence_quality)
    O->>B: BehaviorContext
    B-->>O: AgentFinding (pattern_matched)
    O->>R: RiskContext
    R-->>O: AgentFinding (priority via policy-v2)
    O->>I: InvestigatorContext
    I-->>O: AgentFinding + IncidentReport
```

- Each agent: deterministic core first, then optional LLM narrative, then validation, then template fallback.
- Grounding validator checks schema, event IDs, track numbers, time tokens, frame numbers, prohibited terms, identity terms, and length.
- One transaction per agent step. Step failure rules follow AGENTS section 5.2.

## Contract handoff to the frontend

1. B3 creates every model and router with fixture responses.
2. `scripts/export_openapi.py` writes `contracts/openapi.json` with sorted keys.
3. A snapshot test fails if the committed file differs from the app.
4. The `contract-sync` hook regenerates the file when models change and flags breaking changes.
5. After the M0 freeze, changes are additive only.

## Error model

`MmssError(type, status, detail)` with a global handler returning `application/problem+json`. Handlers also wrap `HTTPException`, `RequestValidationError`, and SlowAPI's 429.

## Configuration

- Environment (`settings.py`): `DATABASE_URL`, `DATA_DIR`, `MAX_UPLOAD_MB`, `MAX_VIDEO_SECONDS`, `DEFAULT_SAMPLING_FPS`, `DEFAULT_CONFIDENCE_THRESHOLD`, `DETECTOR_MODEL`, `INFERENCE_MAX_WIDTH`, `LLM_*`, `LOG_LEVEL`.
- `config_file.json`: endpoint prefixes, tags, routes, rate limits, and the `"mmss"` section with pipeline defaults (confirm frames, lost-track timeout).

## Testing approach

- Unit and property tests run on every save through the `backend-tests` hook (`-m "not slow and not llm"`).
- `FakeDetector`, `SyntheticVideoSource`, `PassthroughTracker`, and `StubClient` make pipeline and agent tests run without a model or network.
- Scripted scenarios S-1 to S-8 run on every merge; real-video scenarios are marked `slow`.
- Property tests P-1 to P-14 map to the invariants (TESTING_STRATEGY section 4).


## Design additions in version 0.2

References: #[[file:documentation/technical/DETECTION_PIPELINE.md]], #[[file:documentation/quality/PRIVACY_REDACTION.md]], #[[file:documentation/technical/LIVE_SOURCES.md]].

### New modules

```text
src/redaction/      RedactedFrame, Redactor, face and plate detectors, pixelation, FakeRedactor
src/detection/      Detector protocol, detector bank, schedules, RF-DETR adapters, FakeDetector
src/tracking/       per-group trackers, PassthroughTracker
src/perception/     confirmation (k of m), association (host, overlap)          pure
src/verification/   Verifier protocol, crop re-detect, VisionClient, StubVisionClient
src/alerts/         templates (pure), dispatcher, webhook sender
src/sources/        RtspVideoSource, reader thread, health, secrets, FakeLiveSource
config/detector_bank.json
ml/                 datasets manifest, train, eval, model cards
```

### Redaction boundary

```text
raw frame (memory) -> general detector (boxes only) -> Redactor.apply() -> RedactedFrame -> everything else
```

- `RedactedFrame` is constructed only by `Redactor.apply()`. Frame store, evidence writer, crop writer, API image responses, and the vision client check the type at their entry point.
- The `general` adapter reads the raw frame once, in memory. Its vehicle boxes feed the plate fallback. Its output is numbers.
- Failure drops the frame and increments `frames_failed` with reason `redaction`.
- Plate model missing means `plate_mode = fallback`. Face model missing means no run starts.

### Detector bank

- `config/detector_bank.json` lists adapters with `name`, `model`, `groups`, `every_n_frames`, and per-class thresholds.
- An adapter without weights loads as `available = false` and is skipped. `GET /api/detectors` reports it.
- Results are merged with class-wise NMS. Boxes are scaled back to source pixels.
- One tracker per moving group. Static groups are deduplicated by overlap across frames.

### Perception and events

```mermaid
flowchart LR
    D[Detections] --> T[Per-group trackers]
    T --> C[Confirmation k of m]
    C --> A[Association]
    A --> E[Candidate events]
    T --> Z[Zone state machine and lifecycle]
    Z --> H[Hold-back emitter]
    E --> H
    H --> R[Incident rules]
```

The hold-back emitter assigns `sequence` at release time so that sequence order equals sort-key order (spec gap G-1). The dwell-during-exit-pending rule is part of the zone state machine (G-2).

### Verification and alerts

```mermaid
flowchart TD
    O[Incident opens] --> P0[Provisional priority policy-v2]
    O -->|candidate rules| X[Crop re-detect verdict]
    X --> M{VLM_ENABLED and rate limit ok}
    M -->|yes| V[VisionClient on redacted crops]
    M -->|no| P1[Provisional priority]
    V --> VV[Validate and store Verification]
    VV --> P1
    P0 --> AL[Alert from fixed template]
    P1 --> AL
    AL --> W[Optional webhook]
```

- Verification runs in the `verify_incident` job. A failure stores `unavailable`.
- `priority_for(rule, verdict, ...)` is one pure function used for the provisional and the final priority.
- A verdict never changes an incident status, dismisses it, or creates it.

### Live sources

- `live_run` job holds the reader thread and the pipeline loop. `MAX_LIVE_SOURCES` limits concurrency.
- Reader keeps only the latest frame. The pipeline takes it at each sampling tick. Old frames are skipped.
- Pre-roll buffer holds redacted frames in memory for evidence.
- `GET /live/frame` returns the latest redacted JPEG, annotated on request, `Cache-Control: no-store`.
- Access gate: HTTP-only cookie set by `/api/auth/login`, enforced by a dependency when `MMSS_ACCESS_TOKEN` is set.
- Retention sweep runs daily in the worker.

### Tests added

- Redaction: pixel checks, hold frames, fallback, fail-closed, type enforcement, leak check (P-15).
- Confirmation (P-16), association (P-17), policy v2 totality (P-18), live backlog bound (P-19), alert templates (P-20).
- Scenarios S-11 to S-23 with `FakeDetector`, `FakeRedactor`, `StubVisionClient`, `FakeLiveSource`.
- Import boundaries extended to `perception/` and alert templates.
