# MMSS Architecture

| Field | Value |
| --- | --- |
| Document version | 0.1 (draft) |
| Last updated | 2026-11-07 |
| Related | [TECH_STACK.md](TECH_STACK.md), [DATA_CONTRACTS.md](DATA_CONTRACTS.md), [API.md](API.md), [AGENTS.md](../../AGENTS.md) |

---

## 1. Architectural principles

1. **Separate ingestion from analysis.** Everything downstream of the `VideoSource` interface works on frames with timestamps. An RTSP source can be added later without touching detection, events, or agents.
2. **Deterministic core, probabilistic edge.** Detection, tracking, zone checks, event generation, incident rules, priority, and report timelines are deterministic code. LLMs only produce narrative text, and that text is validated before storage.
3. **Contracts at every boundary.** Components exchange Pydantic models. Agents receive and return typed objects, never free-form strings.
4. **Long work runs outside the API.** Video analysis and agent workflows run in a worker process. The API only reads and writes the database and files.
5. **Least context for agents.** Each agent receives only the events, rules, and quality notes it needs.
6. **Everything traceable.** Each event, incident, finding, and report links back to a run and its configuration snapshot.

## 2. System context

```mermaid
flowchart LR
    U[Operator / Scenario author] -->|Browser| WEB[MMSS Web UI<br/>Next.js]
    WEB -->|REST /api/*| API[MMSS API<br/>FastAPI]
    API --> DB[(PostgreSQL)]
    API --> FS[(Local data volume)]
    WK[MMSS Worker<br/>Python] --> DB
    WK --> FS
    WK -->|Structured event text only| LLM[OpenAI-compatible LLM<br/>optional]
```

Nothing else is called. No video or image leaves the machine.

## 3. Containers

| Container | Responsibility | Talks to |
| --- | --- | --- |
| `web` | Renders the dashboard, simulator, incident center, and investigation view. Proxies `/api/*` to `api`. | `api` |
| `api` | REST endpoints, upload handling, validation, video streaming, frame serving, queueing jobs, recording reviews, deletion. | `db`, data volume |
| `worker` | Claims jobs. Runs the video pipeline and the agent workflow. Writes detections, events, incidents, findings, reports, and evidence images. | `db`, data volume, LLM |
| `db` | Persistent state and the job queue. | |
| Data volume | Original videos, sampled frames, annotated evidence frames, rendered reports. | |

## 4. Backend components

```text
backend/app/
  api/            FastAPI routers (sessions, runs, zones, events, incidents, frames, health)
  core/           Settings, logging, ID generation, errors (problem+json)
  db/             SQLAlchemy models, session factory, Alembic migrations
  schemas/        Pydantic contracts (the source of truth, see DATA_CONTRACTS.md)
  storage/        File layout, path safety, deletion
  jobs/           Job table access: enqueue, claim, heartbeat, complete, fail
  worker.py       Worker entry point: job loops and crash recovery
  video/          VideoSource protocol, FileVideoSource, metadata probe, frame sampler
  detection/      Detector protocol, RFDetrDetector, FakeDetector (tests)
  tracking/       Tracker protocol, ByteTrack adapter
  zones/          Polygon validation, normalized/pixel transforms, anchor point, point-in-polygon
  events/         Zone state machine, track lifecycle, event emitter
  incidents/      Rule evaluation, candidate incident creation, deduplication, closure
  orchestration/  Incident workflow state machine, context builders, output validation
  agents/         Vision, Behavior, Risk, Investigator agents; templates; prompts
  llm/            LLMClient protocol, OpenAI-compatible client, stub client, grounding validator
  investigation/  Timeline builder, evidence frame selection, report builder, Markdown renderer
```

Dependency rule: `api` and `worker` depend on everything below them. `events`, `zones`, `incidents`, and `investigation` are pure Python with no I/O so they can be property-tested. `agents` depend on `llm` only through the `LLMClient` protocol.

## 5. Video analysis pipeline

```mermaid
flowchart TD
    A[Job claimed: analyze_run] --> B[Open VideoSource]
    B --> C[Frame sampler<br/>every Nth frame]
    C --> D[Save sampled frame JPEG]
    C --> E[Downscale for inference]
    E --> F[Detector<br/>RF-DETR, person only]
    F --> G[Confidence filter]
    G --> H[Tracker<br/>ByteTrack]
    H --> I[Persist detections]
    H --> J[Track lifecycle<br/>started / ended]
    H --> K[Zone state machine<br/>per track x zone]
    J --> L[Event emitter<br/>sequence numbers]
    K --> L
    L --> M[Persist events]
    L --> N[Incident rules]
    N -->|rule fired| O[Open candidate incident]
    N -->|stay closed| P[Close incident sequence<br/>enqueue investigate_incident]
    C -->|every 10 frames| Q[Update run progress]
```

### 5.1 Stages

| Stage | Input | Output | Notes |
| --- | --- | --- | --- |
| Video source | File path | Iterator of `(frame_number, timestamp_seconds, image)` | `FileVideoSource` for MVP. `RtspVideoSource` is a future implementation of the same protocol. |
| Sampler | Source frames, `sampling_fps` | Every `round(source_fps / sampling_fps)`-th frame | Step is at least 1. Frame 0 is always sampled. |
| Frame store | Sampled frame | JPEG at `runs/{run_id}/frames/{frame_number}.jpg` | Max width 1280, quality 80. Used for evidence and the zone editor. |
| Detector | Downscaled frame | Boxes in original pixel coordinates, class, confidence | Boxes are scaled back to source resolution before anything else sees them. |
| Tracker | Detections per frame | Detections with `track_id` | Frame rate parameter = `sampling_fps`. |
| Track lifecycle | Tracked detections | `track_started`, `track_ended` | A track ends when unseen for `track_lost_timeout_seconds` (default 2.0) or at end of video. |
| Zone state machine | Anchor point per track, zones | `zone_entry`, `zone_exit`, `zone_dwell_threshold_exceeded` | See 5.2. |
| Event emitter | Events | Events with run-scoped `sequence` | Sequence is strictly increasing. Events are sorted by `(timestamp, priority of type, track_id)` before numbering, so output is deterministic. |
| Incident rules | Events | Incident open / close actions | See 5.3. |

### 5.2 Zone state machine

Each `(track_id, zone_id)` pair has its own state machine.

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
- **Dwell:** `current_frame_timestamp - entry_timestamp`. While `ExitingPending`, dwell continues to count, because the exit is not yet confirmed.
- **Dwell event:** emitted once per stay, at the first sampled frame where dwell is greater than or equal to the threshold.
- Defaults: `entry_confirm_frames = 2`, `exit_confirm_frames = 2`.

### 5.3 Incident rules

| Rule | Opens an incident when | Sequence closes when |
| --- | --- | --- |
| `prolonged_presence` | `zone_dwell_threshold_exceeded` is emitted for a zone with a dwell threshold | Matching `zone_exit` is emitted |
| `restricted_entry` | `zone_entry` is emitted for a zone with `alert_on_entry = true` | Matching `zone_exit` is emitted |

- **Deduplication key:** `(run_id, rule_id, zone_id, track_id, entry_event_id)`. A unique database constraint enforces it.
- If both rules apply to the same stay, one incident is created and both rules are listed as triggered. The incident is upgraded from `restricted_entry` to `prolonged_presence` when the dwell event arrives.
- When the sequence closes, the incident moves to `pending_analysis` and an `investigate_incident` job is enqueued.

## 6. Time model

- **Video timestamp** (`video_timestamp_seconds`, float) is the single time axis for detections, events, incidents, and reports.
- Source of truth per frame:
  1. `CAP_PROP_POS_MSEC / 1000` if the probe step found it monotonic and consistent with frame rate on the first 100 frames.
  2. Otherwise `frame_number / fps`.
  The method used is stored as `video.timestamp_source` (`container` or `computed`).
- Display format is `mm:ss.s` (or `h:mm:ss.s` for long videos).
- If the session has an optional `simulated_start_time`, the UI can also show simulated wall-clock time as `simulated_start_time + video_timestamp`. It is always labeled "simulated".
- Agents never compute or format timestamps themselves. They receive formatted timestamps in their input and may only repeat them.

## 7. Agent workflow (orchestrator)

The orchestrator is deterministic Python, not an LLM. Details of each agent are in [AGENTS.md](../../AGENTS.md).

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
    O->>DB: load incident, events, detections summary, rules
    O->>O: validate inputs, set status analyzing
    O->>V: VisionContext (tracks, detection stats, gaps)
    V-->>O: AgentFinding (data quality)
    O->>B: BehaviorContext (ordered events, rules, vision quality notes)
    B-->>O: AgentFinding (sequence explanation)
    O->>R: RiskContext (rule matches, measured values, quality, behavior summary)
    R-->>O: AgentFinding (priority + basis)
    O->>I: InvestigatorContext (events, findings, frame candidates)
    I-->>O: AgentFinding + IncidentReport
    O->>O: validate each output (schema + grounding)
    O->>DB: store findings, report, evidence; set status
```

Order: Vision and Behavior do not depend on each other, but they run sequentially in the MVP. Risk needs both. Investigator needs all three. Running Vision and Behavior in parallel is a later optimization.

### 7.1 Incident status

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

Annotations do not change status. Incidents in `open` or `pending_analysis` can be viewed but not reviewed.

## 8. Jobs and the worker

### 8.1 Job types

| Type | Created by | Concurrency | Work |
| --- | --- | --- | --- |
| `analyze_run` | `POST /api/sessions/{id}/analyze` | 1 at a time | Video pipeline for one run. |
| `investigate_incident` | Incident rules when a sequence closes | Up to 2 in parallel | Agent workflow for one incident. |

The worker runs two loops: one for `analyze_run` and one for `investigate_incident`. Agent work does not block frame processing, so incidents can finish investigation while the rest of the video is still being analyzed.

### 8.2 Job lifecycle

- Claim: `UPDATE jobs SET status='running', locked_at=now(), attempts=attempts+1 WHERE id = (SELECT id FROM jobs WHERE status='queued' AND type=$1 ORDER BY created_at FOR UPDATE SKIP LOCKED LIMIT 1) RETURNING *`.
- Heartbeat: the worker updates `heartbeat_at` every 5 seconds.
- Cancellation: the API sets `cancel_requested = true`. The pipeline checks it every sampled frame.
- Crash recovery: on start, and every 30 seconds, the worker marks `running` jobs with `heartbeat_at` older than 60 seconds as `failed`, and their runs or incidents as `failed` or `analysis_incomplete` with an error message. Runs are never retried automatically, because a partial run already wrote events.

### 8.3 Run status

`queued` -> `processing` -> `investigating` (all frames done, incident jobs outstanding) -> `completed` or `completed_with_errors`. Any active state can go to `failed` or `cancelled`.

## 9. Storage

### 9.1 File layout

```text
${DATA_DIR}/
  sessions/{session_id}/
    video/original.mp4
    runs/{run_id}/
      frames/{frame_number}.jpg            sampled frames
      evidence/{frame_number}_{track_id}.jpg annotated evidence frames
      reports/{incident_id}.md               rendered Markdown report
```

- Paths are built only from server-generated IDs. User-supplied filenames are stored as metadata and never used in paths.
- Deleting a session deletes `sessions/{session_id}/` and cascades all rows.

### 9.2 Database tables

`sessions`, `videos`, `zones`, `analysis_runs`, `frames`, `detections`, `tracks`, `events`, `incidents`, `incident_events`, `agent_findings`, `reports`, `reviews`, `jobs`.

All child tables reference their parent with `ON DELETE CASCADE`. Entity fields are defined in [DATA_CONTRACTS.md](DATA_CONTRACTS.md).

## 10. Frontend architecture

### 10.1 Routes

| Route | Screen |
| --- | --- |
| `/` | Overview dashboard |
| `/simulations` | Session list |
| `/simulations/new` | Create session |
| `/simulations/[sessionId]` | Simulation workspace (main screen) |
| `/incidents` | Incident Center |
| `/incidents/[incidentId]` | Incident investigation view |
| `/timeline` | Event timeline across sessions |
| `/settings` | Read-only system settings |

### 10.2 Simulation workspace components

```text
SimulationWorkspace
  SessionHeader            name, camera, location, run selector, status
  VideoStage
    VideoPlayer            <video> with Range-backed source
    DetectionOverlay       <canvas>: boxes, track IDs, zone polygons
    ZoneEditor             click-to-add polygon on paused frame
  AnalysisControls         start, cancel, sampling fps, confidence threshold, progress bar
  ZoneRulesPanel           alert on entry, dwell threshold
  EventTimeline            live list, click to seek, filters
  IncidentStrip            incidents for the current run with status and priority
```

### 10.3 Overlay synchronization

1. When a run is selected, the client loads detections in time windows (`from_seconds`, `to_seconds`) around the playhead and prefetches the next window.
2. On each video frame callback, it finds the latest sampled frame with `timestamp <= currentTime` by binary search.
3. If that frame is older than `1.5 / sampling_fps` seconds, it draws nothing, to avoid showing stale boxes.
4. Boxes are scaled from source pixels to displayed pixels, accounting for letterboxing from `object-fit: contain`.

### 10.4 Provenance in the UI

Every block of content carries one of three labels with a distinct style:

| Label | Meaning | Examples |
| --- | --- | --- |
| Observed | Produced by the vision pipeline or deterministic rules | Events, timestamps, measured dwell, rules triggered, evidence frames |
| AI interpretation | Produced or worded by an agent | Behavior explanation, risk basis text, report summary |
| Human decision | Entered by the operator | Acknowledge, dismiss, notes |

Text produced by a template fallback is still labeled "AI interpretation (template)", because it is a generated explanation rather than a direct observation.

## 11. Error handling

- API errors use RFC 9457 `application/problem+json` with a stable `type` URI per error (see [API.md](API.md)).
- Pipeline errors on a single frame (decode failure) are logged, counted in `run.frames_failed`, and skipped. If more than 5% of sampled frames fail, the run fails.
- Agent errors never delete partial results. The failed agent's finding is stored with `status = failed` and an error message.
- The UI shows run and incident errors in place, not only as toasts.

## 12. Security

- Default binding is `127.0.0.1` for `api` and `web`. The README warns not to expose the stack, because there is no authentication.
- Uploads are streamed to disk in chunks with a size cap. Content is validated by decoding, not by extension alone.
- File paths are built from server IDs only. Frame and video endpoints check that the requested file belongs to the requested session.
- LLM API keys come from environment variables and are excluded from logs and error responses.
- Prompts contain only structured event data. Session names and locations are user input, so they are passed as JSON data fields and never concatenated into instructions.

## 13. Extension points

| Extension | Where it plugs in |
| --- | --- |
| RTSP or WebRTC sources | New `VideoSource` implementation. Runs become open-ended, so progress becomes "elapsed" rather than percentage. |
| More object classes | Detector class filter and per-class confidence thresholds. Events already carry `object_type`. |
| New rules (abandoned object, crowding) | New rule evaluators in `incidents/` that consume the same events. |
| Multiple zones | Already supported by the data model. UI and presets are the remaining work. |
| Run comparison | Runs already store configuration snapshots and deterministic outputs. |
| Push updates | Replace polling with SSE fed by Postgres `LISTEN/NOTIFY`. |

## 14. Repository structure

```text
MMSS/
  .kiro/
    specs/mmss/               requirements.md, design.md, tasks.md
    steering/                 product.md, architecture.md, coding-standards.md, ai-safety.md, event-contracts.md
    hooks/                    *.json hook definitions
  backend/
    app/                      see section 4
    tests/
      unit/  property/  integration/  scenarios/
    pyproject.toml  uv.lock  Dockerfile  alembic.ini
  frontend/
    app/  components/  features/  hooks/  lib/api/
    package.json  package-lock.json  Dockerfile
  sample-videos/
    README.md                 sources, licenses, consent notes (videos not committed unless licensed)
  scenarios/
    warehouse-demo.json       zone and rule presets
  documentation/              this folder
  docker-compose.yml
  .env.example
  LICENSE
  README.md
```