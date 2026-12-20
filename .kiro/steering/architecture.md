---
inclusion: always
---

# MMSS architecture and team boundaries

Full detail: #[[file:documentation/technical/ARCHITECTURE.md]], #[[file:documentation/technical/DETECTION_PIPELINE.md]], #[[file:documentation/technical/LIVE_SOURCES.md]], and #[[file:documentation/technical/API.md]]

## Components

| Component | Role |
| --- | --- |
| `web` (Next.js) | Dashboard, simulator, incident views. Proxies `/api/*` to `api`. |
| `api` (FastAPI) | REST endpoints, upload, video streaming, frames, queueing jobs, reviews, deletion. |
| `worker` (Python) | Claims jobs. Runs the file pipeline, live runs, verification, and the agent workflow. Holds camera streams in memory. |
| `db` (PostgreSQL) | State and the job queue. |
| Data volume `mmss-data` | Videos, sampled frames, evidence images, reports. |

## Data flow

Source (file or authorized camera) -> sampler -> redactor (blur faces and plates, fail-closed) -> detector bank (local trained models) -> per-group trackers and k-of-m confirmation -> association -> events -> incident rules -> verification fast path (second-opinion detector, optional vision-language model on blurred crops) -> provisional priority (policy-v2) -> alert to the operator -> agents and report -> polling UI -> human review.
## Core principles

- **Privacy before storage.** Faces and plates are blurred before a frame is stored, served, or sent. Only `RedactedFrame` can be written, returned, or sent.
- **Deterministic core, probabilistic edge.** Detectors produce boxes. Everything after that (tracking, confirmation, zones, events, rules, priority, alerts, timelines) is plain code. Language models describe, verify, or explain, and their output is validated.
- **Cheap first, expensive last.** Local detectors on every sampled frame. Second-opinion and vision-language checks only for new candidates. Text models once per incident.
- **Contracts at every boundary.** Pydantic models are the source of truth. The frontend uses types generated from `contracts/openapi.json`.
- **Long work runs in the worker**, never in the API process.
- **Polling, not WebSockets.** The frontend polls `/status`, `/events?after_sequence=`, `/alerts`, and (live) `/live/frame`.
- **Video time is the only time axis** for rules (`video_timestamp_seconds`). Live runs add `captured_at`.
- **Humans decide.** Alerts go to the operator only.
## Backend layout (hybrid of the existing template and the docs)

```text
backend/
  main.py  worker.py  requirements.txt  requirements-dev.txt  alembic.ini
  src/api_endpoints/root_endpoint.py
  src/api_endpoints/routers/<resource>_router.py     one file per resource
  src/core_specs/configuration/config_file.json      prefixes, tags, routes, rate limits, "mmss" defaults
  src/core_specs/configuration/settings.py           environment variables
  src/models/                                        Pydantic contracts, enums, class registry
  src/resources/db/  src/resources/storage/
  src/services/                                      business logic called by routers
  src/video/ sources/ redaction/ detection/ tracking/ perception/ zones/ events/ incidents/
  src/verification/ alerts/ jobs/ orchestration/ agents/ llm/ investigation/
  src/utils/                                         template utilities + problem_details.py, ids.py, route_config.py
  tests/unit/ property/ integration/ scenarios/ fixtures/
config/detector_bank.json                            adapters, groups, schedules, thresholds
ml/                                                  datasets manifest, training, evaluation, model cards
```

Pure modules (`zones`, `events`, `incidents`, `perception`, `investigation`, alert templates) do no I/O and never import `llm`, `verification` clients, or network libraries. Modules that handle images accept `RedactedFrame` only.

The worker and API both start from `backend/`, because `config_loader` uses a path relative to the working directory.
## Frontend layout

```text
frontend/
  app/            routes (ARCHITECTURE section 10.1)
  components/ui/  shadcn components
  components/     ProvenanceBadge, PriorityBadge, StatusBadge, TimeDisplay
  features/<area>/
  lib/api/        generated types, client, Zod schemas, query hooks
  mocks/          MSW handlers and fixtures
  e2e/            Playwright
```

## Ownership map

Two people push directly to `main`. File ownership prevents clashes. Never edit a file you do not own; ask the owner instead.

| Path | Owner |
| --- | --- |
| `backend/**` | Backend (Sebastian) |
| `contracts/openapi.json` (generated) | Backend |
| `scenarios/*.json`, `sample-videos/README.md` | Backend |
| Root `docker-compose.yml`, root `.gitignore`, `backend/.env.example`, `config/detector_bank.json` | Backend |
| `.kiro/steering/*` | Backend (partner proposes edits) |
| `.kiro/specs/mmss-backend/`, backend hooks (`backend-tests`, `contract-sync`) | Backend |
| `.kiro/skills/` backend skills: `mmss-fastapi`, `mmss-pydantic-contracts`, `mmss-database-jobs`, `mmss-video-pipeline`, `mmss-detection-tracking`, `mmss-zones-events`, `mmss-llm-agents`, `mmss-backend-testing`, `mmss-docker-compose` | Backend |
| `documentation/technical/*.md`, `documentation/quality/TESTING_STRATEGY.md`, `documentation/technical/RUNTIME_AGENTS.md` | Backend |
| `frontend/**` (including `frontend/Dockerfile`, `frontend/.gitignore`) | Frontend (partner) |
| `.kiro/specs/mmss-frontend/`, frontend hooks (`frontend-checks`) | Frontend |
| `.kiro/skills/` frontend skills: `mmss-nextjs-app`, `mmss-api-client`, `mmss-video-overlay`, `mmss-ui-design`, `mmss-frontend-testing` | Frontend |
| Root `README.md`, `documentation/KIRO_WRITEUP.md`, `documentation/product/DEMO_SCENARIOS.md` | Frontend |
| `.kiro/hooks/safety-language-check` | Shared (either may edit after telling the other) |
| `ml/**` (model track) | Suggested: Frontend, to be confirmed. Until then: Backend |
| `.kiro/skills/mmss-safety-review`, `.kiro/skills/mmss-team-workflow` | Shared (either may edit after telling the other) |

## Push rules

1. Run `git pull --rebase` before every push.
2. Keep commits small: one task step each.
3. Never commit `.env` or secrets.
4. After the M0 contract freeze (Nov 9), contract changes are additive only.
5. A breaking contract change requires telling the partner first and regenerating `contracts/openapi.json` in the same commit.
