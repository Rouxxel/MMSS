# MMSS Implementation Plan A: Backend

| Field | Value |
| --- | --- |
| Owner | Sebastian (backend) |
| Document version | 0.1 |
| Last updated | 2026-11-07 |
| Kiro spec | `.kiro/specs/mmss-backend/` |
| Partner plan | [IMPLEMENTATION_PLAN_FRONTEND.md](IMPLEMENTATION_PLAN_FRONTEND.md) |
| Related | [PRD.md](../product/PRD.md), [ARCHITECTURE.md](../technical/ARCHITECTURE.md), [API.md](../technical/API.md), [DATA_CONTRACTS.md](../technical/DATA_CONTRACTS.md), [AGENTS.md](../../AGENTS.md), [TESTING_STRATEGY.md](../quality/TESTING_STRATEGY.md) |

This plan covers everything under `backend/`, the shared infrastructure files, and the backend half of the Kiro setup. It starts from the existing FastAPI template in `backend/`.

---

## 1. Ownership map

Both people push directly to `main`. File ownership replaces pull-request review. Never edit a file you do not own; ask the owner.

| Path | Owner | The other person |
| --- | --- | --- |
| `backend/**` | Backend | Never edits |
| `contracts/openapi.json` (generated) | Backend | Reads only |
| `scenarios/*.json`, `sample-videos/README.md` | Backend | Reads only |
| Root `docker-compose.yml`, root `.env.example`, root `.gitignore` | Backend | Asks for changes |
| `.kiro/steering/*` | Backend | Proposes edits in chat |
| `.kiro/specs/mmss-backend/`, `.kiro/hooks/backend-tests.json`, `.kiro/hooks/contract-sync.json` | Backend | |
| `.kiro/skills/` backend skills: `mmss-fastapi`, `mmss-pydantic-contracts`, `mmss-database-jobs`, `mmss-video-pipeline`, `mmss-detection-tracking`, `mmss-zones-events`, `mmss-llm-agents`, `mmss-backend-testing`, `mmss-docker-compose` | Backend | |
| `documentation/technical/*.md`, `documentation/quality/TESTING_STRATEGY.md`, root `AGENTS.md` | Backend | |
| `frontend/**` (including `frontend/Dockerfile`, `frontend/.gitignore`) | Frontend | Never edits |
| `.kiro/specs/mmss-frontend/`, `.kiro/hooks/frontend-checks.json` | Frontend | |
| `.kiro/skills/` frontend skills: `mmss-nextjs-app`, `mmss-api-client`, `mmss-video-overlay`, `mmss-ui-design`, `mmss-frontend-testing` | Frontend | |
| Root `README.md`, `documentation/KIRO_WRITEUP.md`, `documentation/product/DEMO_SCENARIOS.md` | Frontend | Sends notes |
| `.kiro/hooks/safety-language-check.json` | Shared | Tell the other person before editing |
| `.kiro/skills/mmss-safety-review`, `.kiro/skills/mmss-team-workflow` | Shared | Tell the other person before editing |
| Demo footage | Both | Recorded together |

## 2. Push rules

1. Run `git pull --rebase` before every push.
2. Keep commits small: one task step each.
3. Never commit `.env` or secrets.
4. After the M0 contract freeze (Nov 9), contract changes are additive only.
5. A breaking contract change requires telling the partner first and regenerating `contracts/openapi.json` in the same commit.

## 3. Shared milestones

| Milestone | Date | Backend delivers | Frontend delivers |
| --- | --- | --- | --- |
| M0 Contract | Nov 9 | B1 to B3: `contracts/openapi.json`, stub endpoints, steering | F1: shell running in Compose |
| M1 Foundation | Nov 11 | B4, B8 spike results | F2, F3 on the real sessions API |
| M2 Video | Nov 17 | B5 to B10 | F4 to F7 |
| M3 Incidents | Nov 23 | B11 to B13 | F8 to F10 |
| M4 Product | Nov 29 | B14, B15 | F11, F12 (except recording) |
| Freeze | Nov 30 | Bug fixes only | Bug fixes, record video Dec 2, submit Dec 3 |

## 4. Dependencies between the plans

Dotted lines are the only hard dependencies. The frontend builds against mock data and switches each screen to the real API when the matching backend task lands.

```mermaid
flowchart LR
    subgraph Backend[Plan A: Backend]
      B1[B1 Foundation + .kiro] --> B2[B2 Core infra]
      B2 --> B3[B3 Contract skeleton]
      B3 --> B4[B4 Sessions]
      B4 --> B5[B5 Video] --> B6[B6 Zones]
      B6 --> B7[B7 Jobs + worker]
      B3 --> B8[B8 Detector spike]
      B7 --> B9[B9 Detection + tracking]
      B8 --> B9
      B9 --> B10[B10 Events] --> B11[B11 Incidents]
      B11 --> B12[B12 Agents + reports]
      B12 --> B13[B13 Review] --> B14[B14 LLM] --> B15[B15 Hardening]
    end
    subgraph Frontend[Plan B: Frontend]
      F1[F1 Scaffold + .kiro] --> F2[F2 API layer + mocks]
      F2 --> F3[F3 Sessions + Overview] --> F4[F4 Upload + player]
      F4 --> F5[F5 Zone editor] --> F6[F6 Run + timeline]
      F6 --> F7[F7 Overlay] --> F8[F8 Incident Center]
      F8 --> F9[F9 Investigation] --> F10[F10 Review]
      F10 --> F11[F11 Runs, Timeline, Settings] --> F12[F12 Polish + demo]
    end
    B3 -. contract .-> F2
    B4 -. real API .-> F3
    B5 -. real API .-> F4
    B6 -. real API .-> F5
    B10 -. real API .-> F6
    B9 -. real API .-> F7
    B11 -. real API .-> F8
    B12 -. real API .-> F9
    B13 -. real API .-> F10
```

## 5. Template findings

These issues in the imported template are fixed in B1 and B2.

| Issue | Fix |
| --- | --- |
| `backend/.gitignore` ignores `test_*.py` and `*_test.py`, so pytest files would never be committed | Remove both lines (B1) |
| SlowAPI limits of 3 to 25 per minute would block one-per-second polling | Polling endpoints 600/min, upload 10/min, in `config_file.json` (B2) |
| `python-multipart` missing, so uploads fail | Add it (B2) |
| Redis enabled but unused | Remove from `root_endpoint.py`, `main.py`, `src/resources/cache/`, requirements, and Compose (B1) |
| Postgres commented out | Enable in the root Compose file (B1) |
| Errors are plain `HTTPException` | Global RFC 9457 `problem+json` handler (B2) |
| `config_loader` uses a path relative to the working directory | Start both `main.py` and `worker.py` from `backend/` (B1, B7) |
| Example routers, service, and models | Delete (B1) |

Docs to update in B15 so they match this plan: ARCHITECTURE sections 4 and 14 (hybrid layout), TECH_STACK (uv becomes pip, Ruff and mypy become pylint), TESTING_STRATEGY (commands).

## 6. Target layout (hybrid)

```text
backend/
  main.py                    API entry (template)
  worker.py                  new: worker entry, run from backend/
  requirements.txt           pinned runtime dependencies
  requirements-dev.txt       pytest, hypothesis, pytest-cov, httpx, pylint
  alembic.ini
  scripts/                   export_openapi.py, benchmark_detector.py
  src/
    api_endpoints/root_endpoint.py
    api_endpoints/routers/<resource>_router.py      one file per resource
    core_specs/configuration/config_file.json       + "mmss" section (defaults, limits)
    core_specs/configuration/settings.py            env vars (DATABASE_URL, DATA_DIR, LLM_*)
    models/                  Pydantic contracts per DATA_CONTRACTS.md
    resources/db/            SQLAlchemy models, session, alembic/versions
    resources/storage/       file layout and deletion, built on secure_file_io
    services/                business logic called by routers
    video/ detection/ tracking/ zones/ events/
    incidents/ orchestration/ agents/ llm/ investigation/ jobs/
    utils/                   template utilities + problem_details.py, ids.py
  tests/
    unit/ property/ integration/ scenarios/ fixtures/
```

## 7. Resources to provide

These are open inputs. Add them when available; tasks that need them say so.

| Resource | Needed by | Notes |
| --- | --- | --- |
| OpenAI-compatible LLM provider, base URL, and model | B14 | Must support JSON schema or JSON mode. Put the key in `.env` only. |
| Demo footage and supporting clips (S-1 to S-7) | B8, B15 | Record together. Follow [SAFETY_AND_PRIVACY.md](../quality/SAFETY_AND_PRIVACY.md) section 6. |
| Demo laptop specs | B8 | CPU model and RAM, for the performance spike. |
| Real zone coordinates for `warehouse-demo.json` | B6 | Taken from the recorded footage. |

## 8. Kiro setup notes

- Steering lives in `.kiro/steering/`. The backend owns it.
- Hooks are in `.kiro/hooks/`. Open Kiro's **Agent Hooks** panel once after pulling to confirm each hook loads. If one does not load or the format differs in your Kiro version, recreate it in that panel with the same trigger and prompt.
- Check off tasks in `.kiro/specs/mmss-backend/tasks.md` as you finish them.

- Skills live in `.kiro/skills/<name>/SKILL.md`. Kiro loads a skill when your request matches its description, or you can name it in chat. Read the matching skill before you start a task.

### Skills by task

| Task | Skills |
| --- | --- |
| B1 | `mmss-docker-compose`, `mmss-fastapi`, `mmss-backend-testing`, `mmss-team-workflow` |
| B2 | `mmss-fastapi`, `mmss-database-jobs`, `mmss-backend-testing` |
| B3 | `mmss-pydantic-contracts`, `mmss-fastapi`, `mmss-backend-testing` |
| B4 | `mmss-fastapi`, `mmss-database-jobs` |
| B5 | `mmss-fastapi`, `mmss-video-pipeline` |
| B6 | `mmss-zones-events`, `mmss-pydantic-contracts` |
| B7 | `mmss-database-jobs`, `mmss-video-pipeline`, `mmss-docker-compose` |
| B8 | `mmss-detection-tracking`, `mmss-docker-compose` |
| B9 | `mmss-detection-tracking`, `mmss-video-pipeline`, `mmss-database-jobs` |
| B10 | `mmss-zones-events`, `mmss-backend-testing` |
| B11 | `mmss-zones-events`, `mmss-database-jobs` |
| B12 | `mmss-llm-agents`, `mmss-backend-testing`, `mmss-safety-review` |
| B13 | `mmss-fastapi`, `mmss-database-jobs` |
| B14 | `mmss-llm-agents`, `mmss-safety-review` |
| B15 | `mmss-backend-testing`, `mmss-safety-review`, `mmss-docker-compose` |

---

## 9. Tasks

### Task B1: Repository foundation and `.kiro` setup

- **Objective:** the repo has the Kiro structure, a working Compose setup with `db` and `api`, and a cleaned template.
- **Guidance:**
  - Confirm the `.kiro/` files from this plan are committed: steering, `specs/mmss-backend/`, hooks.
  - Fix `backend/.gitignore`: remove `test_*.py` and `*_test.py`.
  - Delete `specific_router_group_1/`, `specific_router_group_2/`, `src/resources/example_item_service.py`, and `src/models/models_example.py`.
  - Remove Redis: drop `get_redis_status` from `root_endpoint.py` and `close_redis` from `main.py`, delete `src/resources/cache/`, remove `redis` from requirements.
  - Move health to `/api/health` (config entry in `config_file.json`).
  - Root `docker-compose.yml`:
    - `db`: postgres:17, internal only, volume `mmss-db`.
    - `api`: builds `backend/` (`DOCKERFILE`), port `127.0.0.1:8000:8000`, volume `mmss-data:/data`, `env_file: .env`.
    - `web`: placeholder that builds `frontend/Dockerfile` on `127.0.0.1:3000:3000`. Comment it out until the partner finishes F1.
  - Root `.env.example` with every variable in [TECH_STACK.md](../technical/TECH_STACK.md) section 5.2. No secrets.
  - Remove `backend/docker-compose.yml` or leave a comment pointing to the root file.
  - Update `backend/DOCKERFILE`: point the health check at `/api/health`, run `alembic upgrade head` before starting the API, create `/data` owned by `appuser`, and add a `HOST` env override that defaults to `127.0.0.1` so `python main.py` does not listen on the LAN (see `mmss-docker-compose`).
- **Tests:** `tests/integration/test_health.py` calls `/api/health` and gets 200 with `status: ok`.
- **Demo:** `docker compose up db api` serves `/api/health` and `/docs`. `.kiro/` is committed.
- **Unblocks:** F1 (the `web` service slot).

### Task B2: Core infrastructure

- **Objective:** shared plumbing used by every later task.
- **Guidance:**
  - Add pinned dependencies: `sqlalchemy`, `alembic`, `psycopg[binary]`, `python-multipart`, `python-ulid`. Create `requirements-dev.txt`.
  - `settings.py` reads environment variables. Add an `"mmss"` section to `config_file.json` for defaults and limits.
  - SQLAlchemy engine and session factory in `src/resources/db/`. Alembic setup with migration `0001` creating `sessions`. The `api` container runs `alembic upgrade head` before starting.
  - `src/utils/ids.py`: prefixed ULIDs (`ses_`, `vid_`, and so on).
  - `src/utils/problem_details.py`: `MmssError(type, status, detail)` and global handlers for `MmssError`, `HTTPException`, `RequestValidationError`, and the SlowAPI 429. All return `application/problem+json`.
  - Rate limits per resource in `config_file.json`: polling endpoints 600/min, upload 10/min, others 120/min.
  - `tests/conftest.py`: temporary `DATA_DIR`, a test database (`mmss_test` on the Compose `db`, or testcontainers), and `TestClient`.
- **Tests:** problem details shape for 404, 422, 429, and a custom `MmssError`; ID prefix and sort order.
- **Demo:** unknown routes return `problem+json`; migrations run automatically on start.
- **Unblocks:** nothing directly.

### Task B3: Contract skeleton

- **Objective:** every endpoint in [API.md](../technical/API.md) exists with its final request and response models, returns fixture data, and `contracts/openapi.json` is committed.
- **Guidance:**
  - Implement every Pydantic model and enum from [DATA_CONTRACTS.md](../technical/DATA_CONTRACTS.md) in `src/models/`, with `extra="forbid"` on inbound models.
  - Create router files: `health`, `system`, `stats`, `sessions`, `video`, `zones`, `scenarios`, `runs`, `detections`, `events`, `incidents`, `reviews`, `reports`, `frames`. Each route has a typed `response_model`.
  - Stubs return fixtures from `tests/fixtures/contract_examples.py` that match the warehouse demo in [DEMO_SCENARIOS.md](../product/DEMO_SCENARIOS.md).
  - `scripts/export_openapi.py` writes `contracts/openapi.json` with sorted keys.
  - Tell the partner the contract is frozen as v1.0.
- **Tests:** P-12 round-trip for every model; `extra="forbid"` rejection tests; snapshot test that the committed `openapi.json` matches the app.
- **Demo:** Swagger lists every endpoint; the partner can run `npm run gen:api`.
- **Unblocks:** F2.

### Task B4: Sessions, stats, system

- **Objective:** sessions, stats, and system endpoints backed by the database.
- **Guidance:**
  - `src/services/sessions_service.py` handles CRUD.
  - `DELETE` cascades rows and calls `src/resources/storage` to remove `sessions/{id}/`. Call `secure_file_io.set_allowed_root(DATA_DIR)` at startup.
  - Pagination with `limit` and `cursor`.
  - `/api/system` never shows `LLM_API_KEY` or credentials in `LLM_BASE_URL`.
- **Tests:** create, list, get, delete; delete removes the directory; name and camera ID validation.
- **Demo:** create and delete sessions in Swagger.
- **Unblocks:** F3.

### Task B5: Video upload, metadata, streaming, preview frame

- **Objective:** real upload and playback support.
- **Guidance:**
  - Add `opencv-python-headless`.
  - Stream uploads in 1 MB chunks with the size cap; check extension and MIME type; probe with OpenCV; choose the timestamp source; move to `video/original.mp4`. Migration for `videos`.
  - `GET /video` with Range support. Check whether the installed Starlette `FileResponse` handles ranges; if not, write a small handler.
  - `GET /preview-frame?t=` returns a JPEG, max width 1280.
- **Tests:** fixture MP4 created with `cv2.VideoWriter` in conftest; 413, 415, 422 (corrupted file), 409 (second upload); metadata values; timestamp-source choice; Range request returns 206.
- **Demo:** upload the demo clip and play it from `/api/sessions/{id}/video` in a browser.
- **Unblocks:** F4.

### Task B6: Zones and scenario presets

- **Objective:** zone storage with geometry validation.
- **Guidance:**
  - Add `shapely`.
  - `src/zones/geometry.py`: normalized and pixel conversion, anchor point (bottom-center), polygon validity (3 to 32 points, simple, area above 0.0005), `covers` for inside checks.
  - `PUT /zones` replaces zones. The MVP accepts exactly one zone. Sets session status to `ready` when a video and a zone exist. Migration for `zones`.
  - `scenarios/warehouse-demo.json` served by `GET /api/scenarios`. Use placeholder coordinates until footage exists.
- **Tests:** geometry unit tests; property tests P-8 and P-9.
- **Demo:** apply the preset; an invalid polygon returns `zone-invalid`.
- **Unblocks:** F5.

### Task B7: Job queue, worker, analysis runs (no detection yet)

- **Objective:** start, cancel, and watch a run that walks through sampled frames.
- **Guidance:**
  - Migrations for `jobs`, `analysis_runs`, and `frames`.
  - `src/jobs/`: enqueue, claim with `FOR UPDATE SKIP LOCKED`, heartbeat every 5 s, sweep stale jobs (60 s), cancel flag.
  - `worker.py`: two loops (`analyze_run`, `investigate_incident`). Start it from `backend/`.
  - `src/video/`: `VideoSource` protocol, `FileVideoSource`, `SyntheticVideoSource`, sampler. Save frame JPEGs; update progress every 10 frames.
  - Endpoints: `POST /analyze` (409 `run-active` or `session-not-ready`), `POST /runs/{id}/cancel`, `/status`, `/runs`, `/frames/{n}` (raw frames only for now).
  - Add the `worker` service to Compose (same image, `command: python worker.py`).
- **Tests:** P-1 sampler property; claim, heartbeat, sweep; full run lifecycle with a synthetic source; cancel keeps partial progress.
- **Demo:** start a run in Swagger and watch `/status` reach 100%.
- **Unblocks:** part of F6 (progress bar).

### Task B8: Detector adapter and performance spike

- **Objective:** choose the detector variant and defaults, measured on the demo laptop.
- **Guidance:**
  - Add `rfdetr`, `torch` (CPU wheels through `--extra-index-url https://download.pytorch.org/whl/cpu`), `supervision`, `trackers`.
  - `src/detection/`: `Detector` protocol, `RFDetrDetector` (person class only, downscale to `INFERENCE_MAX_WIDTH`, scale boxes back), `FakeDetector` (scripted JSON timeline).
  - `src/tracking/`: `Tracker` protocol, ByteTrack adapter (fallback: supervision's ByteTrack), `PassthroughTracker`.
  - `scripts/benchmark_detector.py` reports frames per second for Nano and Small at widths 640 and 960, inside Docker.
  - Record results in [TECH_STACK.md](../technical/TECH_STACK.md). Confirm the checkpoint license and record it in `backend/MODEL_LICENSES.md`. Download weights during `docker build`.
  - Confirm or adjust NFR-1 and the default `sampling_fps`.
- **Tests:** box scaling unit test; `FakeDetector` follows its script; `slow` smoke test of the real model on one frame.
- **Demo:** benchmark output and the chosen defaults.
- **Unblocks:** nothing directly. Needs: demo laptop and a sample clip.

### Task B9: Detections and tracking in the pipeline

- **Objective:** runs produce tracked detections for the overlay.
- **Guidance:**
  - Wire the detector and tracker into the worker pipeline. Tracker frame rate equals `sampling_fps`.
  - Migrations for `detections` and `tracks`. Compute track statistics (observed and expected frames, mean and min confidence).
  - Real `GET /detections?from_seconds&to_seconds`: grouped by frame, includes empty frames, window of 60 s or less.
  - `GET /frames/{n}?annotated=true&track_id=` draws the box and zone with supervision and caches under `evidence/`.
- **Tests:** integration run with `FakeDetector` stores the expected detections; window limit; annotated frame is cached.
- **Demo:** the demo clip produces detections with stable track IDs.
- **Unblocks:** F7.

### Task B10: Events

- **Objective:** deterministic, ordered events.
- **Guidance:**
  - `src/events/track_lifecycle.py`, `src/events/zone_state_machine.py` ([ARCHITECTURE.md](../technical/ARCHITECTURE.md) section 5.2), `src/events/emitter.py` (sequence by the documented sort key).
  - Migration for `events`.
  - Real `GET /events?after_sequence=` with filters by type, track, and zone.
  - A unit test asserts that `src/events/` and `src/zones/` never import `src/llm/`.
  - Resolve two spec gaps first, each with a failing test, and update ARCHITECTURE.md in the same commit: (1) event numbering versus events discovered late with earlier timestamps (hold-back watermark, so `sequence` order matches INV-2 and `after_sequence` polling), and (2) a dwell threshold crossed while an exit is pending. Details in `mmss-zones-events`.
- **Tests:** property tests P-2 to P-7; scripted scenarios S-1, S-2, S-5, S-8.
- **Demo:** the demo clip yields entry, dwell, and exit events at the expected times.
- **Unblocks:** F6.

### Task B11: Incident rules

- **Objective:** candidate incidents open, deduplicate, and close.
- **Guidance:**
  - `src/incidents/rules.py`: `prolonged_presence`, `restricted_entry`, and the upgrade from one to the other for the same stay.
  - Migration for `incidents` with a unique constraint on `(run_id, rule_id, zone_id, track_id, entry_event_id)`.
  - On close: status `pending_analysis`, enqueue `investigate_incident`. Until B12, the investigate loop marks the incident `analysis_incomplete` with error "not implemented".
  - Cancel and video end close open incidents.
  - Real endpoints: `GET /sessions/{id}/incidents`, `GET /api/incidents` (filters and ordering per API.md 4.7), `GET /api/incidents/{id}`.
- **Tests:** rule unit tests; INV-7; P-5; scenarios S-3, S-3b, S-3c, S-4, S-7.
- **Demo:** a run on the demo clip opens one incident.
- **Unblocks:** F8.

### Task B12: Orchestrator, deterministic agents, evidence, reports (LLM off)

- **Objective:** the full investigation runs with templates only.
- **Guidance:**
  - `src/orchestration/`: workflow, one context builder per agent, step failure rules ([AGENTS.md](../../AGENTS.md) section 5.2), one transaction per step.
  - `src/agents/`: Vision, Behavior, Risk (`policy-v1`), and Investigator deterministic cores, plus template text.
  - `src/investigation/`: timeline builder, evidence selection (max 6, ordered), report builder, Markdown renderer.
  - Migrations for `agent_findings`, `reports`, `incident_events`.
  - Real `GET /report?format=json|markdown`.
- **Tests:** every Vision signal; Behavior pattern checks; priority boundaries; P-13; P-14; template snapshots; PROH-8 (no bytes, base64, or paths in any context); agent-failure integration test; scenario S-6.
- **Demo:** the demo incident reaches `awaiting_human_review`, priority `medium`, with evidence frames and a report.
- **Unblocks:** F9.

### Task B13: Human review

- **Objective:** operators can record decisions.
- **Guidance:**
  - Migration for `reviews` (append-only).
  - `POST /review` with dismiss-reason and note rules and the status transitions in [ARCHITECTURE.md](../technical/ARCHITECTURE.md) section 7.1. Returns 409 `incident-not-reviewable` for `open`, `pending_analysis`, and `analyzing`.
  - Reviews appear in the report's `human_review` at read time.
- **Tests:** every valid and invalid transition; dismiss without a reason returns 422; annotate without a note returns 422.
- **Demo:** acknowledge, then dismiss; both appear in the history.
- **Unblocks:** F10.

### Task B14: LLM layer

- **Objective:** optional narrative text that is grounded and validated.
- **Guidance:**
  - Add `openai`.
  - `src/llm/`: `LLMClient` protocol, `OpenAICompatibleClient` (structured output first, then JSON mode; temperature 0; timeout; one retry with violations listed), `StubClient`, grounding validator, `prohibited_terms.py`.
  - Versioned prompts in `src/agents/prompts/` (`behavior-v1.md`, `risk-v1.md`, `investigator-v1.md`).
  - Turn on the LLM layer in Behavior, Risk, and Investigator when `LLM_ENABLED=true`.
  - Pick the default model (PRD OQ-5) and record it in TECH_STACK.
- **Tests:** P-10, P-11; fallback test (two ungrounded responses give `template_fallback`); timeout test; `llm`-marked manual evaluation on 10 incidents.
- **Demo:** the same incident shows `generation.method = llm` with the LLM on and templates with it off.
- **Unblocks:** nothing new (F9 already shows provenance). Needs: LLM provider and key.

### Task B15: Hardening, real-video scenarios, docs

- **Objective:** a backend reliable enough for the demo.
- **Guidance:**
  - Real-video scenario tests marked `slow`, timestamps within plus or minus 1.0 s.
  - Run the demo clip 10 times in a row with identical events and incidents.
  - Structured JSON logs that include `session_id`, `run_id`, and `incident_id`.
  - Update ARCHITECTURE (sections 4 and 14), TECH_STACK (pip, pylint), and TESTING_STRATEGY (commands). Write `sample-videos/README.md` (source, license, consent).
  - Final version pins in both requirements files.
- **Tests:** full suite and `slow` suite pass.
- **Demo:** the complete backend flow on the demo clip with no network access (`LLM_ENABLED=false`).
- **Unblocks:** F12.
