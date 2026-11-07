# MMSS Tech Stack

| Field | Value |
| --- | --- |
| Document version | 0.1 (draft) |
| Last updated | 2026-11-07 |
| Related | [ARCHITECTURE.md](ARCHITECTURE.md), [PRD.md](../product/PRD.md) |

This document lists the technologies MMSS uses, why each was chosen, and the licensing constraints that shaped the choices.

---

## 1. Constraints that drive the stack

1. **Repository license is MIT.** The hackathon requires an OSI-approved license, and the repo already uses MIT. Every runtime dependency must be compatible with distributing the project under MIT. This rules out AGPL-3.0 dependencies such as the Ultralytics YOLO package (see section 6).
2. **CPU-only demo hardware.** Docker on a Windows laptop does not give reliable GPU access. Detection must be usable on CPU.
3. **Four weeks of build time.** Prefer libraries with batteries included over custom implementations.
4. **Offline demo.** Model weights must be baked into the image, and the LLM must be optional.
5. **Typed contracts end to end.** Pydantic models are the source of truth. Frontend types are generated from the OpenAPI schema.

## 2. Stack overview

| Layer | Choice | License | Purpose |
| --- | --- | --- | --- |
| Frontend framework | Next.js (App Router) + React + TypeScript (strict) | MIT | Dashboard and simulator UI |
| UI styling | Tailwind CSS | MIT | Styling with a dark theme |
| UI components | shadcn/ui (Radix primitives) | MIT | Accessible base components (dialogs, tables, tabs, badges) |
| Icons | lucide-react | ISC | Icons |
| Server state | TanStack Query | MIT | Fetching, caching, and polling API data |
| Runtime validation (frontend) | Zod | MIT | Validate API responses at the boundary |
| API types | openapi-typescript | MIT | Generate TypeScript types from FastAPI's OpenAPI schema |
| Video playback | HTML5 `<video>` + `<canvas>` overlay | n/a | Playback with synchronized detection overlays |
| Backend framework | FastAPI + Uvicorn | MIT / BSD-3 | REST API |
| Data models | Pydantic v2 + pydantic-settings | MIT | Schemas, validation, configuration |
| ORM and migrations | SQLAlchemy 2.x + Alembic | MIT | Database access and schema migrations |
| Database driver | psycopg 3 | LGPL-3.0 (dynamic use is MIT-compatible) | PostgreSQL driver |
| Database | PostgreSQL 17 or newer | PostgreSQL License | Sessions, runs, detections, events, incidents, findings, reviews, job queue |
| Video decoding | OpenCV (`opencv-python-headless`) | Apache-2.0 | Metadata, frame extraction, JPEG encoding |
| Object detection | RF-DETR (`rfdetr`), Nano or Small COCO checkpoint | Apache-2.0 (verify per checkpoint, see 6.2) | Person detection |
| Deep learning runtime | PyTorch, CPU build | BSD-3 | Runs RF-DETR |
| Tracking | ByteTrack from Roboflow `trackers` | Apache-2.0 | Anonymous within-video tracking |
| CV utilities | Roboflow `supervision` | MIT | `Detections` container, box and label annotators for evidence frames |
| Zone geometry | Shapely | BSD-3 | Polygon validation and point-in-polygon tests |
| LLM client | `openai` Python SDK with configurable `base_url` | Apache-2.0 | OpenAI-compatible chat completions with structured output |
| Background jobs | PostgreSQL job table + dedicated worker process | n/a | Long-running analysis outside the API process |
| Realtime updates | HTTP polling (TanStack Query `refetchInterval`) | n/a | Progress, new events, incident status |
| File storage | Local Docker volume | n/a | Videos, frames, evidence images, reports |
| Packaging | Docker Compose | Apache-2.0 | Reproducible local deployment |

## 3. Backend details

### 3.1 Language and tooling

| Tool | Choice | Notes |
| --- | --- | --- |
| Python | 3.12 | Broad wheel support for PyTorch, OpenCV, and Shapely. |
| Package manager | uv | Fast installs and a committed `uv.lock`. Already anticipated by the repo `.gitignore`. |
| Lint and format | Ruff (lint + format) | One tool for both. |
| Type checking | mypy (strict on `schemas`, `events`, `orchestration`, `agents`) | Strictness where contracts live. |
| Tests | pytest, Hypothesis, pytest-cov, httpx (`TestClient`) | Hypothesis drives the property-based tests in [TESTING_STRATEGY.md](../quality/TESTING_STRATEGY.md). |

### 3.2 Why FastAPI + Pydantic

The blueprint calls for formal Pydantic contracts. FastAPI turns those same models into request validation and an OpenAPI schema. The frontend generates its types from that schema, so there is one source of truth for every contract.

### 3.3 Why a Postgres job table instead of Celery or Redis

- Analysis jobs are few (one per run) and long (minutes). A queue broker adds a service without adding value at this scale.
- The worker claims jobs with `SELECT ... FOR UPDATE SKIP LOCKED`, which is safe with more than one worker.
- Job state lives next to run state, so a restart can detect and fail orphaned jobs (NFR-5).
- FastAPI `BackgroundTasks` was rejected because CPU-heavy inference inside the API process would slow down API requests (NFR-3), and a restart would lose the job silently.

### 3.4 Why polling instead of WebSockets

The worker is a separate process, so pushing updates would need a message channel between worker and API (for example Postgres `LISTEN/NOTIFY`) plus a WebSocket or SSE endpoint. Polling the status endpoint every second, and the events endpoint with an `after_sequence` cursor, is simpler and meets the demo's needs. Server-Sent Events are the planned upgrade if polling causes visible lag.

### 3.5 Video handling

- `opencv-python-headless` avoids GUI dependencies in the container.
- Timestamps come from `CAP_PROP_POS_MSEC` when it is reliable, and from `frame_number / fps` otherwise. The method used is recorded in the video metadata (see [ARCHITECTURE.md](ARCHITECTURE.md), section 6).
- Demo clips are transcoded ahead of time to constant frame rate H.264 MP4 with `ffmpeg`. Runtime transcoding is a stretch goal.

### 3.6 Detection and tracking

- **RF-DETR Nano or Small** is the default detector. The exact variant is chosen in the Phase 1 performance spike, based on frames per second on the demo laptop CPU. Only the COCO `person` class is kept in the MVP.
- **ByteTrack** from Roboflow `trackers` assigns track IDs. If the `trackers` API does not fit, `supervision`'s built-in ByteTrack is the fallback. Both are permissively licensed.
- The tracker's frame rate parameter is set to the sampling rate, not the source frame rate, so that its lost-track buffer is measured correctly.
- The detector is behind a `Detector` protocol, so tests can use a scripted fake detector and the model can be swapped later.

### 3.7 LLM integration

- One `LLMClient` interface with two implementations:
  - `OpenAICompatibleClient`: uses the `openai` SDK with `LLM_BASE_URL`, so it works with OpenAI, Azure OpenAI-compatible gateways, and local servers such as Ollama, vLLM, or LM Studio that expose the same API.
  - `StubClient`: returns canned, schema-valid responses for tests and offline demos.
- Requests use structured output (`response_format` with a JSON schema) when the server supports it, and JSON mode otherwise. Every response is validated with Pydantic and the grounding validator ([AGENTS.md](../../AGENTS.md), section 3).
- Temperature 0. Timeout 20 seconds. One retry with the validation error included. Then template fallback.

## 4. Frontend details

| Tool | Choice | Notes |
| --- | --- | --- |
| Runtime | Node.js 24 LTS | Current LTS line at time of writing. |
| Package manager | npm (lockfile committed) | Fewest setup steps for judges. |
| Lint and format | ESLint (Next.js config) + Prettier | |
| Type checking | `tsc --noEmit` | Run by a Kiro hook after frontend changes. |
| Unit tests | Vitest + React Testing Library | |
| Property tests | fast-check | Coordinate transforms between video pixels, display pixels, and normalized zone coordinates. |
| End-to-end | Playwright (Should) | One test that walks the demo scenario with the stub LLM. |

Key frontend decisions:

- **Next.js rewrites proxy `/api/*` to FastAPI.** The browser talks to one origin, so no CORS setup is needed in the default deployment.
- **Overlays are drawn on a canvas**, not burned into a re-encoded video. This avoids transcoding, lets the user toggle overlays, and keeps the original video untouched. `requestVideoFrameCallback` is used where available for frame-accurate sync, with `requestAnimationFrame` as the fallback.
- **The simulation workspace is a client component tree.** Server components are used only for static shells.

## 5. Infrastructure

### 5.1 Docker Compose services

| Service | Image base | Ports | Notes |
| --- | --- | --- | --- |
| `db` | `postgres:17` | 5432 (internal only) | Named volume `mmss-db`. |
| `api` | `python:3.12-slim` + backend | `127.0.0.1:8000` | Runs Alembic migrations on start, then Uvicorn. |
| `worker` | Same image as `api` | none | Runs `python -m app.worker`. Mounts the same data volume. |
| `web` | `node:24-slim` + frontend | `127.0.0.1:3000` | Next.js production build. |

Volumes: `mmss-data` (videos, frames, evidence, reports) shared by `api` and `worker`; `mmss-db` for Postgres.

Model weights are downloaded during `docker build` into the image, so no download happens at demo time (NFR-10).

### 5.2 Configuration (environment variables)

| Variable | Default | Purpose |
| --- | --- | --- |
| `DATABASE_URL` | `postgresql+psycopg://mmss:mmss@db:5432/mmss` | Database connection |
| `DATA_DIR` | `/data` | Root of file storage |
| `MAX_UPLOAD_MB` | `500` | Upload size limit |
| `MAX_VIDEO_SECONDS` | `600` | Video duration limit |
| `DEFAULT_SAMPLING_FPS` | `5` | Default sampling rate |
| `DEFAULT_CONFIDENCE_THRESHOLD` | `0.40` | Default detector threshold |
| `DETECTOR_MODEL` | `rfdetr-nano` | Detector variant |
| `INFERENCE_MAX_WIDTH` | `960` | Downscale frames to this width before inference |
| `LLM_ENABLED` | `false` | Turn LLM narratives on or off |
| `LLM_PROVIDER` | `openai_compatible` | `openai_compatible` or `stub` |
| `LLM_BASE_URL` | `https://api.openai.com/v1` | Any OpenAI-compatible endpoint |
| `LLM_API_KEY` | (empty) | Secret. Never logged. Never committed. |
| `LLM_MODEL` | (empty, must be set when enabled) | Model name |
| `LLM_TIMEOUT_SECONDS` | `20` | Per-request timeout |
| `CORS_ORIGINS` | `http://localhost:3000` | Only needed if the API is called directly |
| `LOG_LEVEL` | `INFO` | Logging level |

An `.env.example` with these keys and no secrets is committed. `.env` is already ignored by `.gitignore`.

## 6. Licensing decisions

### 6.1 Rejected: Ultralytics YOLO

The blueprint proposes a YOLO-family detector. The common way to use one is the `ultralytics` package, which is licensed under AGPL-3.0. Ultralytics states that using it without an Enterprise License requires open-sourcing the entire project under AGPL-3.0 ([Ultralytics License](https://www.ultralytics.com/license)). That conflicts with the repository's MIT license, so MMSS does not depend on it.

### 6.2 Chosen: RF-DETR + supervision + trackers

- Roboflow describes RF-DETR as distributed under Apache-2.0 and recommends it for use with `supervision` ([supervision traffic analysis example](https://github.com/roboflow/supervision/blob/develop/examples/traffic_analysis/README.md)).
- `supervision` is MIT licensed ([LICENSE](https://github.com/roboflow/supervision/blob/develop/LICENSE.md)).
- Roboflow `trackers` provides ByteTrack and other trackers under Apache-2.0 ([Trackers docs](https://trackers.roboflow.com/2.1.0/)).

**Action at setup time:** confirm that the specific RF-DETR checkpoint used (Nano or Small) is Apache-2.0. Some larger checkpoints may be released under a different model license. Record the confirmed license in `backend/MODEL_LICENSES.md`.

### 6.3 Other notes

- psycopg 3 is LGPL-3.0. Using it as an unmodified, dynamically imported library is compatible with distributing MMSS under MIT.
- COCO-pretrained weights are trained on the COCO dataset, whose images carry various Flickr licenses. This is standard practice for pretrained detectors, but it is worth one sentence in the README.
- Sample videos have their own licenses. See [SAFETY_AND_PRIVACY.md](../quality/SAFETY_AND_PRIVACY.md), section 6.

## 7. Version policy

- Use the latest stable release of each dependency at project setup (Phase 1), then pin exact versions in `uv.lock` and `package-lock.json`.
- Do not upgrade major versions after the Phase 3 milestone unless a bug forces it.
- Record the chosen versions in the root README for judges.

## 8. Alternatives considered

| Area | Alternative | Why not chosen |
| --- | --- | --- |
| Detector | Ultralytics YOLO | AGPL-3.0 conflicts with MIT (section 6.1). |
| Detector | YOLOX (Apache-2.0) | Viable, but less maintained tooling and no direct `supervision` integration. Kept as a fallback. |
| Detector | Hugging Face `transformers` DETR or RT-DETR | Viable and permissive, but heavier and slower on CPU for this use. |
| Tracker | DeepSORT | Uses appearance embeddings. Unneeded and closer to re-identification, which is out of scope. |
| Orchestration | LangGraph | The workflow is a fixed four-step sequence. A plain Python state machine is easier to test. Revisit only if branching or human-in-the-loop pauses inside the graph are needed. |
| Queue | Celery + Redis | Extra service with no benefit at this scale (section 3.3). |
| Realtime | WebSockets | Needs a worker-to-API channel. Polling is enough for the MVP (section 3.4). |
| Database | SQLite | Simpler, but concurrent writes from API and worker plus `SKIP LOCKED` job claiming favor Postgres. |
| Overlay | Server-rendered annotated video | Needs re-encoding, larger storage, no toggle. |