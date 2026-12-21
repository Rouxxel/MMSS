# MMSS Tech Stack

| Field | Value |
| --- | --- |
| Document version | 0.2 (draft) |
| Last updated | 2026-12-01 |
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
| Object detection (detector bank) | RF-DETR (`rfdetr`): pretrained COCO base model for `general`, team fine-tuned models for `weapons`, `hazards`, `signs` | Apache-2.0 code. Base models Apache-2.0. Fine-tuned weights inherit dataset terms (see 6.4). | Person, animal, vehicle, and specialist candidate detection |
| Face detection (redaction only) | YuNet through OpenCV `FaceDetectorYN` | MIT (weights from the OpenCV model zoo) | Finds faces to blur. No recognition. |
| License plate detection (redaction only) | RF-DETR fine-tuned on a licensed plate dataset, with a vehicle lower-band fallback | Depends on dataset | Finds plates to blur |
| Second-opinion detector | Larger RF-DETR variant on a full-resolution crop. Optional zero-shot detector (for example OWLv2). Check the model card license before use. | Apache-2.0 for RF-DETR base models | Verification of candidates |
| Deep learning runtime | PyTorch, CPU build | BSD-3 | Runs RF-DETR |
| Tracking | ByteTrack from Roboflow `trackers` | Apache-2.0 | Anonymous within-video tracking |
| CV utilities | Roboflow `supervision` | MIT | `Detections` container, box and label annotators for evidence frames |
| Zone geometry | Shapely | BSD-3 | Polygon validation and point-in-polygon tests |
| LLM client | `openai` Python SDK with configurable `base_url` | Apache-2.0 | OpenAI-compatible chat completions with structured output |
| Vision-language client | `openai` SDK with a multimodal model behind an OpenAI-compatible endpoint (hosted or local) | Apache-2.0 (SDK) | Candidate verification on redacted crops. Off by default. |
| Live capture | OpenCV with the FFmpeg backend (RTSP over TCP), reader thread | Apache-2.0 | Camera input |
| Secrets at rest | `cryptography` (Fernet) with `MMSS_SECRET_KEY` | Apache-2.0 / BSD | Encrypts camera URLs |
| Alert webhook | `httpx` or `requests` | BSD / Apache-2.0 | One templated POST to the operator's endpoint. Optional. |
| Model training (`ml/`) | `rfdetr` training API on a notebook or rented GPU | Apache-2.0 | Fine-tune specialist detectors |
| Dev RTSP simulator | MediaMTX plus FFmpeg looping a test clip | MIT (MediaMTX) | Test live mode without a camera. Compose dev profile. |
| Background jobs | PostgreSQL job table + dedicated worker process | n/a | Long-running analysis outside the API process |
| Realtime updates | HTTP polling (TanStack Query `refetchInterval`) | n/a | Progress, new events, incident status |
| File storage | Local Docker volume | n/a | Videos, frames, evidence images, reports |
| Packaging | Docker Compose | Apache-2.0 | Reproducible local deployment |

## 3. Backend details

### 3.1 Language and tooling

| Tool | Choice | Notes |
| --- | --- | --- |
| Python | 3.12 | Broad wheel support for PyTorch, OpenCV, and Shapely. |
| Package manager | pip with `requirements.txt` and `requirements-dev.txt` | Exact pins (`package==x.y.z`). CPU-only PyTorch comes from `--extra-index-url`. This replaced the `uv` plan: the template already used pip, and Docker builds are the same either way. |
| Lint | pylint with `backend/.pylintrc` | Score 9.9 or higher. Type hints on every public function. |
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

- **RF-DETR Nano or Small** is the default detector. The exact variant is chosen in the Phase 1 performance spike, based on frames per second on the demo laptop CPU. The `general` adapter keeps person, animal, and vehicle classes, and COCO knife and baseball bat as low-trust candidates. Specialist classes come from the fine-tuned adapters. Faces and plates are handled by the redactor and are never saved as detections.
- **ByteTrack** from Roboflow `trackers` assigns track IDs. If the `trackers` API does not fit, `supervision`'s built-in ByteTrack is the fallback. Both are permissively licensed.
- The tracker's frame rate parameter is set to the sampling rate, not the source frame rate, so that its lost-track buffer is measured correctly.
- The detector is behind a `Detector` protocol, so tests can use a scripted fake detector and the model can be swapped later.

#### 3.6.1 Detector benchmark (spike B3.4, 2026-11-09)

Measured with `scripts/benchmark_detector.py` on the development laptop (CPU only, no GPU, torch 2.15 CPU, RF-DETR 1.12). Source: one 1920x1080 frame of a crowd clip with about 40 people. Times are milliseconds per frame, median over 12 frames after warm-up. The numbers are noisy because other work (Docker, builds) was running on the same machine, so read them as a ratio, not as exact values.

| Model | Inference width | Detector only (ms) | Detector + face redaction (ms) |
| --- | --- | --- | --- |
| RF-DETR Nano | 640 | 257 | 472 (noisy; about 270 when the machine is quiet) |
| RF-DETR Nano | 960 | 338 | 427 |
| RF-DETR Small | 640 | 643 | 585 |
| RF-DETR Small | 960 | 649 | 644 |

Redaction alone cost about 10 to 12 ms per 1080p frame at width 640 (`scripts/benchmark_redaction.py`), under 5% of the Nano detector time (NFR-13 budget: 25%). That setting missed most small faces; the production setting is now width 1280 at about 47 ms, about 15% of the 0.318 s per-frame total (see 3.6.2).

End to end in Docker (worker container, 69 sampled frames of the crowd clip at 5 fps, with detection, redaction, tracking, events and database writes): 0.43 s per sampled frame at width 640 and 0.65 s at width 960.

**Decisions**
- Default model: **RF-DETR Nano**. Small is about 2.5 times slower, with no gain that matters for a zone demo.
- Default `INFERENCE_MAX_WIDTH`: **640**. Width 960 costs about 50% more time per frame.
- Default `DEFAULT_SAMPLING_FPS`: stays **5**.
- **NFR-1** (2-minute 1080p clip in 4 minutes or less): 600 sampled frames at about 0.4 s is about 240 s, right at the limit on this laptop. If the demo clip runs long, use 3 fps (about 145 s) and say so in the write-up. Re-measure on the demo machine before recording.

#### 3.6.2 Final performance table (Phase 8, 2026-12-01)

Measured on the development laptop, CPU only, nothing else running. The crowd clip is 13.6 s at 25 fps, 1920x1080, which gives 69 sampled frames at 5 fps. Times are for the Docker worker unless stated.

| Stage or adapter | Measured | How |
| --- | --- | --- |
| `general` (RF-DETR Nano, width 640) plus redaction (width 1280, score 0.3), ByteTrack, event engine, database writes | **0.318 s per sampled frame** (warm average of 3 runs: 0.300, 0.315, 0.338; the first run after a restart took 0.409 s) | Run status polled through the API: `queued` to frames done, 69 frames, 20.7 to 23.3 s |
| Face redaction alone (YuNet at width 1280, score 0.3, plus pixelation) | about 47 ms per 1080p frame (median over 6 frames of the crowd clip). The earlier 8 to 10 ms was at width 640, which missed most small faces (PRIVACY_REDACTION section 7.1). | Probe on 6 real frames; `scripts/benchmark_redaction.py` times noise images at width 640 only |
| Whole run including the four agents for 17 incidents (LLM off) | 21.8 to 24.9 s warm (29.8 s for the first run) | Same polling, until `completed` |
| Second-opinion detector for verification (RF-DETR Small, or Nano if the Small weights are absent) | runs once per candidate incident on up to three crops, not per frame | Not benchmarked separately: crops are small, and the job runs in its own worker loop |
| `weapons`, `hazards`, `signs` specialist adapters | **not measured** | Their weights do not exist yet (model track). The bank reports them as unavailable. |
| Live run, Docker, simulator on the same CPU | about 0.5 processed frames per second at a 5 fps sampling rate; frames are dropped by design, delay stays bounded | Measured in Phase 7 while the x264 simulator competed for the CPU. A real camera needs no encoder, so expect more. |

- **NFR-1** (2-minute 1080p clip, 4 minutes or less): 600 sampled frames at 0.318 s is about **191 s**. Met on this machine with a margin of about 50 s. The margin was larger (167 s) before the face detector was widened to find small faces; privacy was judged worth the 50 ms per frame. It was not tested on a second machine. Setting `REDACTION_INFERENCE_WIDTH=960` saves about 30 ms per frame and finds fewer small faces.
- **NFR-2** (agent workflow for one incident, LLM off, 2 s or less): investigations run in parallel with frame processing, and after the last frame the remaining ones finished within 1.1 to 1.6 s (difference between "frames done" and "completed" in four runs at the earlier redaction setting; not re-timed). A single incident was not timed on its own. With the LLM on (`nvidia/nemotron-3-super-120b-a12b` on Nebius): per-step latency in the `evaluate_llm.py` run was about 1.3 to 3.2 s per LLM call, so NFR-2's 30-second budget with the LLM enabled has headroom even with the occasional retry.
- **Image size:** `mmss-api` and `mmss-worker` are 4.58 GB each (same image, shared layers on disk). PyTorch CPU, RF-DETR and the model weights make up most of it.
- **Cold build time (`docker compose build --no-cache api`), measured 2026-11-24:** about 32 minutes, from 10:54:30 to the image being written at 11:26:51. Almost all of it was network time, not CPU: a single RF-DETR Nano weights download (349 MB) took 11.5 minutes at roughly 530 KiB/s on the network available during the test, and `apt-get install build-essential curl` spent several more minutes fetching Debian packages at 100 to 300 KB/s. This number is dominated by the test machine's download speed on the day, not by the Dockerfile; a faster connection would cut it sharply. Rebuilds after a code change reuse the weights layer and take well under a minute for the code layers.
- The detector benchmark in section 3.6.1 is kept for the width and model comparison. Its end-to-end figure of 0.43 s per frame was measured while other work ran on the machine; the figure above is the quiet-machine value.

### 3.7 LLM integration

- One `LLMClient` interface with two implementations:
  - `OpenAICompatibleClient`: uses the `openai` SDK with `LLM_BASE_URL`, so it works with OpenAI, Azure OpenAI-compatible gateways, and local servers such as Ollama, vLLM, or LM Studio that expose the same API.
  - `StubClient`: returns canned, schema-valid responses for tests and offline demos.
- Requests use structured output (`response_format` with a JSON schema) when the server supports it, and JSON mode otherwise. Every response is validated with Pydantic and the grounding validator ([RUNTIME_AGENTS.md](RUNTIME_AGENTS.md), section 3).
- Temperature 0. Timeout 20 seconds. One retry with the validation error included. Then template fallback.

**Chosen models (PRD OQ-5), evaluated 2026-11-24.** Provider: Nebius AI Studio (`https://api.tokenfactory.nebius.com/v1`), OpenAI-compatible.

- **Text LLM: `nvidia/nemotron-3-super-120b-a12b`.** Run with `backend/scripts/evaluate_llm.py` against 10 synthetic incidents covering Behavior, Risk and Investigator: 26 of 30 steps were accepted (the rest fell back cleanly to templates, never blocking a result). Accepted text was neutral, cited only allowed events and timestamps, and the Risk explanation always carried the required disclaimer. Two other Nemotron models on the same endpoint (`nvidia/Nemotron-3_5-Lightning`, `nvidia/NVIDIA-Nemotron-3-Nano-30B-A3B`) are reasoning models that can spend the fixed 600-token budget on hidden reasoning against the real `risk-v1.md` prompt and return empty content (see `.kiro/steering/learnings.md`); `nemotron-3-super-120b-a12b` also reports nonzero `reasoning_tokens` but stayed inside budget on every case tried. `Qwen/Qwen3-30B-A3B-Instruct-2507` was the previous default and also works; Nemotron was chosen to keep both the text and vision models on the same model family.
- **VLM: `nvidia/Nemotron-3.5-Super-VL`.** Smoke-tested directly against `OpenAICompatibleVisionClient` with a redacted synthetic crop (through `load_stored_frame`, never a raw array): it correctly reported `inconclusive` with low confidence on random noise rather than guessing a verdict, and the reply passed the grounding validator (no identity terms, no prohibited terms, correct schema).
- Provider model IDs on Nebius were re-listed live from `GET {base_url}/models` before being trusted, per `.kiro/steering/learnings.md` (a remembered ID can be stale or wrong and fails with `404 model_not_found`).
- Both are recorded in `backend/.env` (`LLM_MODEL`, `VLM_MODEL`). Running the full 10-incident evaluation again before the demo, and a short manual read of the 10 reports for tone, is still worthwhile but was not repeated beyond the run above.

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
- **Overlays are drawn on a canvas**, not burned into a re-encoded video. This avoids a second transcode for overlays and lets the user toggle them. The stored video itself is a redacted WebM/VP8 copy of the upload (see [PRIVACY_REDACTION.md](../quality/PRIVACY_REDACTION.md) section 6.1). `requestVideoFrameCallback` is used where available for frame-accurate sync, with `requestAnimationFrame` as the fallback.
- **The simulation workspace is a client component tree.** Server components are used only for static shells.

## 5. Infrastructure

### 5.1 Docker Compose services

| Service | Image base | Ports | Notes |
| --- | --- | --- | --- |
| `db` | `postgres:17` | 5432 (internal only) | Named volume `mmss-db`. |
| `api` | `python:3.12-slim` + backend | `127.0.0.1:8080` (container port 8000) | Runs Alembic migrations on start, then Uvicorn. |
| `worker` | Same image as `api` | none | Runs `python worker.py` (analysis, live runs, verification, investigation, retention sweep). Mounts the same data volume. |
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
| `INFERENCE_MAX_WIDTH` | `640` | Downscale frames to this width before inference |
| `LLM_ENABLED` | `false` | Turn LLM narratives on or off |
| `LLM_BASE_URL` | `https://api.openai.com/v1` | Any OpenAI-compatible endpoint |
| `LLM_API_KEY` | (empty) | Secret. Never logged. Never committed. |
| `LLM_MODEL` | (empty, must be set when enabled) | Model name |
| `LLM_TIMEOUT_SECONDS` | `20` | Per-request timeout |
| `CORS_ORIGINS` | `http://localhost:3000` | Only needed if the API is called directly |
| `LOG_LEVEL` | `INFO` | Logging level |
| `LOG_FORMAT` | `json` | `json` (one object per line with `session_id`, `run_id`, `incident_id`) or `text`. Credentials in URLs are always scrubbed. |
| `HOST` | `127.0.0.1` | API listen address. Compose sets `0.0.0.0` inside the container; the published port is bound to `127.0.0.1`. |
| `DETECTOR_BANK` | `config/detector_bank.json` | Adapters, groups, schedules, thresholds |
| `FACE_MODEL_PATH` | `/models/yunet.onnx` | Face detector weights baked into the image |
| `PLATE_MODEL` | (empty) | Plate detector name; empty uses the vehicle-lower-band fallback only (no plate model is shipped) |
| `PLATE_FALLBACK` | `vehicle_lower_band` | Plate fallback behavior |
| `REDACTION_PADDING` | `0.25` | Box expansion when blurring |
| `REDACTION_HOLD_FRAMES` | `3` | Sampled frames to keep the last boxes |
| `CONFIRM_K`, `CONFIRM_M` | `3`, `5` | Frames needed to confirm a candidate |
| `VERIFY_CROP_REDETECT` | `true` | Run the second-opinion detector |
| `VERIFY_MODEL` | `rfdetr-small` | Second-opinion detector; falls back to the Nano weights when the Small file is absent |
| `VLM_ENABLED` | `false` | Enable vision-language verification |
| `VLM_BASE_URL`, `VLM_API_KEY`, `VLM_MODEL` | (empty) | Multimodal endpoint. Key is a secret. |
| `VLM_TIMEOUT_SECONDS` | `30` | Per-request timeout |
| `VLM_MAX_CALLS_PER_MINUTE` | `6` | Rate limit |
| `ALERT_WEBHOOK_URL` | (empty) | Optional operator webhook. Empty means off. |
| `LIVE_ENABLED` | `false` | Enable live sources |
| `MMSS_ACCESS_TOKEN` | (empty) | Required for live mode. Secret. |
| `MMSS_SECRET_KEY` | (empty) | Required for live mode. Encrypts camera URLs. Secret. |
| `MAX_LIVE_SOURCES` | `1` | Concurrent live runs |
| `LIVE_PREROLL_SECONDS` | `10` | In-memory redacted frames kept for evidence |
| `LIVE_MAX_FRAME_AGE_SECONDS` | `2.0` | A live frame older than this is skipped |
| `LIVE_OFFLINE_AFTER_SECONDS` | `15` | No frame for this long marks the source offline |
| `LIVE_MAX_RUN_HOURS` | `12` | A live run stops by itself after this long |
| `AUTH_COOKIE_HOURS` | `12` | Lifetime of the access cookie |
| `RETENTION_DAYS` | `7` | Delete live data after this many days |

`backend/.env.example` with these keys and no secrets is committed. `backend/.env` is ignored by git. Docker Compose reads `backend/.env` for the api and worker services (container paths and the database URL are set by `docker-compose.yml`). The frontend has its own environment file if it needs one; there is no root `.env.example`.

## 6. Licensing decisions

### 6.1 Not used by default: Ultralytics YOLO (see OD-1)

The blueprint proposes a YOLO-family detector. The common way to use one is the `ultralytics` package, which is licensed under AGPL-3.0. Ultralytics states that using it without an Enterprise License requires open-sourcing the entire project under AGPL-3.0 ([Ultralytics License](https://www.ultralytics.com/license)). That conflicts with the repository's MIT license, so MMSS does not depend on it unless the team chooses option B in OD-1 (section 6.5).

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

- Dependencies are pinned to exact versions in `backend/requirements.txt` and `backend/requirements-dev.txt` (and `package-lock.json` for the frontend). Nothing uses a range.
- Do not upgrade major versions after the Phase 3 milestone unless a bug forces it.
- Record the chosen versions in the root README for judges.

## 8. Alternatives considered

| Area | Alternative | Why not chosen |
| --- | --- | --- |
| Detector | Ultralytics YOLO | AGPL-3.0 conflicts with MIT. Open decision OD-1 (section 6.5). |
| Detector | YOLOX (Apache-2.0) | Viable, but less maintained tooling and no direct `supervision` integration. Kept as a fallback. |
| Detector | Hugging Face `transformers` DETR or RT-DETR | Viable and permissive, but heavier and slower on CPU for this use. |
| Tracker | DeepSORT | Uses appearance embeddings. Unneeded and closer to re-identification, which is out of scope. |
| Orchestration | LangGraph | The workflow is a fixed four-step sequence. A plain Python state machine is easier to test. Revisit only if branching or human-in-the-loop pauses inside the graph are needed. |
| Queue | Celery + Redis | Extra service with no benefit at this scale (section 3.3). |
| Realtime | WebSockets | Needs a worker-to-API channel. Polling is enough for the MVP (section 3.4). |
| Database | SQLite | Simpler, but concurrent writes from API and worker plus `SKIP LOCKED` job claiming favor Postgres. |
| Overlay | Server-rendered annotated video | Needs re-encoding, larger storage, no toggle. |

### 6.4 Specialist model data (new in 0.2)

- Weights fine-tuned on a dataset carry that dataset's terms. Before training, record each dataset's license, source, class list, and whether derived weights may be redistributed in `ml/datasets/MANIFEST.md`. Drop datasets with unclear terms.
- Publish each model with a model card listing training data, licenses, metrics, and known failures.
- Weights are not committed to the repository. The Docker build downloads them from a pinned URL and checks a SHA-256 hash.
- Face detector weights (YuNet) are MIT licensed. Record the file hash.

### 6.5 Decision OD-1: detector family (decided: option A)

Two options were considered. Both satisfied the hackathon's open-source license rule.

| Option | Repository license | Effect |
| --- | --- | --- |
| A (chosen in B5.0) | MIT | RF-DETR everywhere. More training work for weapons, fire, and signs. |
| B | AGPL-3.0 | Ultralytics YOLO. Easiest training and many public weights. The whole repository must be released under AGPL-3.0. |

The pipeline depends only on the `Detector` protocol. Switching means one adapter, one dependency, and the LICENSE file. Decided in B5.0: option A, RF-DETR; the repository stays MIT. Details: [DETECTION_PIPELINE.md](DETECTION_PIPELINE.md) section 9.
