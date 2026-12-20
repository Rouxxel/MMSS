# System Architecture

Baseline written on 2026-12-20 from the code as it exists. The full design (pipeline stages, zone state machine, time model, agent workflow, job lifecycle, security) is in [`documentation/technical/ARCHITECTURE.md`](../technical/ARCHITECTURE.md), the schemas and invariants in [`DATA_CONTRACTS.md`](../technical/DATA_CONTRACTS.md), the endpoints in [`API.md`](../technical/API.md), and the runtime agents in [`RUNTIME_AGENTS.md`](../technical/RUNTIME_AGENTS.md). Those documents win over this summary.

## 1. Directory & File Map
```text
MMSS/
  backend/
    main.py                     FastAPI app: routers, problem+json handlers, rate limiter, startup checks
    worker.py                   job worker: claims Postgres jobs, runs analyze_run / verify_incident / investigate_incident
    alembic.ini                 migrations config (versions in src/resources/db/migrations/versions/0001..0008)
    config/detector_bank.json   detector adapters, schedules, class mapping
    scripts/                    export_openapi, download_weights, benchmarks, evaluate_llm, scan_stored_frames
    src/
      api_endpoints/routers/    one router per resource (19 routers + shared.py)
      services/                 business logic called by routers (one *_service.py per resource, mappers.py)
      models/                   Pydantic v2 contracts (source of truth for the API)
      resources/db/             SQLAlchemy base, session, ORM records, Alembic migrations
      resources/storage/        file paths and the redacted frame store
      core_specs/configuration/ settings.py (env), config_file.json (routes, constants), config_loader.py
      video/                    frame sources, sampling, metadata probe
      redaction/                face (YuNet) and plate blur, fail-closed RedactedFrame type
      perception/               detector bank, RF-DETR adapters, specialist adapters, tracking
      zones/ events/ incidents/ pure logic: geometry, event engine, incident rules, priority policy
      investigation/            pure logic: timeline, evidence selection, report builder
      verification/             second-opinion crop re-detect, optional VLM check
      orchestration/ agents/    deterministic agent workflow; Vision, Behavior, Risk, Investigator agents; prompts
      llm/                      OpenAI-compatible client, grounding validator, prohibited terms
      jobs/ pipeline/           Postgres job queue and sweeps; run analysis
      alerts/ sources/ auth/    alerts and webhook; live camera sources; access gate
      utils/                    logging, log context, IDs, limiter, problem details, secure file I/O
    tests/
      unit/ property/ integration/   pytest + Hypothesis; fixtures/ holds contract examples and real-footage goldens
  contracts/openapi.json        exported API contract (generated, do not hand-edit)
  scenarios/warehouse-demo.json demo scenario preset
  sample-videos/README.md       clip provenance (no videos committed)
  ml/                           model track: datasets manifest, train skeleton, eval scripts + tests, model card template
  documentation/                product/, technical/, quality/, plans/, specs/ (this file)
  .kiro/                        Kiro steering, specs, hooks, and 20 mmss-* skills
  docker-compose.yml            db, api, worker; profiles test (db-test) and rtsp-sim
  (frontend/ does not exist yet)
```

## 2. Module Boundaries & Responsibilities
- **API (`main.py`, `src/api_endpoints/routers/`):** HTTP only. Routers validate with `src/models` and call `src/services`. Never runs detection.
- **Services (`src/services/`):** per-resource business logic and DB access; map ORM records to contract models (`mappers.py`). `contract_stubs.py` is referenced by nothing (B0 leftover).
- **Contracts (`src/models/`):** Pydantic v2 models with `extra="forbid"` and prefixed ULID IDs (`id_types.py`). Changes flow to `contracts/openapi.json` via `scripts/export_openapi.py`.
- **Persistence (`src/resources/db/`, `src/resources/storage/`):** SQLAlchemy 2 ORM records and Alembic migrations; file storage under `DATA_DIR`. Only redacted pixels are stored, except uploaded originals in file mode.
- **Worker (`worker.py`, `src/jobs/`, `src/pipeline/`):** claims jobs from the Postgres job table, heartbeats, stale-job sweep, and runs the video pipeline: sample, redact, detect, track, events, incidents.
- **Pure logic (`src/zones/`, `src/events/`, `src/incidents/`, `src/investigation/`):** no I/O and never import `src/llm/`. Enforced by `tests/unit/test_import_boundaries.py`.
- **Perception & redaction (`src/perception/`, `src/redaction/`, `src/video/`):** the detector bank reads the raw frame once in memory; everything that stores, serves, or sends pixels takes a `RedactedFrame`.
- **Agents (`src/orchestration/`, `src/agents/`, `src/llm/`, `src/verification/`):** a deterministic orchestrator runs Vision, Behavior, Risk, Investigator, plus Visual Verification on the fast path. Models may only write text that passes the grounding validator. Priority comes from the `policy-v2` table, never from a model.
- **Live, alerts, auth (`src/sources/`, `src/alerts/`, `src/auth/`):** off unless `LIVE_ENABLED`, `MMSS_ACCESS_TOKEN`, and `MMSS_SECRET_KEY` are all set; alerts go to the operator only (in-app and an optional webhook).
- **Model track (`ml/`):** standalone; `ml/eval` loads adapters through the backend's `build_bank`.

## 3. Data Models & API Contracts
- Source of truth: `backend/src/models/*.py`; exported contract `contracts/openapi.json` (version 0.2.0, 35 paths, 41 operations); schemas, enums, and invariants in [`DATA_CONTRACTS.md`](../technical/DATA_CONTRACTS.md); errors are `application/problem+json` (`src/utils/problem_details.py`).
- Core entities: Session, Video, Zone, AnalysisRun (frozen config snapshot), Job, Frame, Detection, Track, Event (with `sequence`), Incident, AgentFinding, Report, Review, Verification, Alert, Source, LiveFrame.
- Contract rule from the plan: after the M0 freeze, changes are additive only; a breaking change needs a regenerated `contracts/openapi.json` in the same commit.

## 4. Shared / High-Contention Files
Edit these serially (one in-flight issue at a time):
- `backend/main.py` — router registration.
- `backend/src/core_specs/configuration/config_file.json` and `settings.py` — route config, constants, env settings.
- `backend/.env.example` — every new env var.
- `backend/src/models/__init__.py`, `enums.py`, `id_types.py` — shared contract types.
- `contracts/openapi.json` — regenerated by any contract change; the snapshot test fails on drift.
- `backend/src/resources/db/migrations/versions/` — linear Alembic chain; two parallel migrations conflict on `down_revision`.
- `backend/src/resources/db/models/__init__.py` — ORM registry.
- `backend/tests/conftest.py` — shared fixtures and the forced-off env flags.
- `backend/config/detector_bank.json` — detector bank configuration.
- `docker-compose.yml` — all services.
- `backend/src/llm/prohibited_terms.py` and `src/agents/prompts/` — the safety wording contract.
