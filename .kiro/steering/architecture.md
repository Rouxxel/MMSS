---
inclusion: always
---

# MMSS architecture and team boundaries

Full detail: #[[file:documentation/technical/ARCHITECTURE.md]] and #[[file:documentation/technical/API.md]]

## Components

| Component | Role |
| --- | --- |
| `web` (Next.js) | Dashboard, simulator, incident views. Proxies `/api/*` to `api`. |
| `api` (FastAPI) | REST endpoints, upload, video streaming, frames, queueing jobs, reviews, deletion. |
| `worker` (Python) | Claims jobs. Runs the video pipeline and the agent workflow. |
| `db` (PostgreSQL) | State and the job queue. |
| Data volume `mmss-data` | Videos, sampled frames, evidence images, reports. |

## Data flow

Upload -> OpenCV frame sampling -> RF-DETR person detection -> ByteTrack anonymous tracking -> zone state machine -> structured events -> incident rules -> orchestrator -> Vision, Behavior, Risk, Investigator agents (in that order) -> findings and report -> polling UI -> human review.

## Core principles

- **Deterministic core, probabilistic edge.** Detection, tracking, zone checks, events, incident rules, priority, timelines, and evidence selection are plain code. The LLM only writes narrative text, and that text is validated.
- **No frames to the LLM.** Agents receive structured event data only.
- **Contracts at every boundary.** Pydantic models are the source of truth. The frontend uses types generated from `contracts/openapi.json`.
- **Long work runs in the worker**, never in the API process.
- **Polling, not WebSockets.** The frontend polls `/status` and `/events?after_sequence=` every second while a run is active.
- **Video time is the only time axis** (`video_timestamp_seconds`).

## Backend layout (hybrid of the existing template and the docs)

```text
backend/
  main.py  worker.py  requirements.txt  requirements-dev.txt  alembic.ini
  src/api_endpoints/root_endpoint.py
  src/api_endpoints/routers/<resource>_router.py     one file per resource
  src/core_specs/configuration/config_file.json      prefixes, tags, routes, rate limits, "mmss" defaults
  src/core_specs/configuration/settings.py           environment variables
  src/models/                                        Pydantic contracts
  src/resources/db/  src/resources/storage/
  src/services/                                      business logic called by routers
  src/video/ detection/ tracking/ zones/ events/ incidents/
  src/orchestration/ agents/ llm/ investigation/ jobs/
  src/utils/                                         template utilities + problem_details.py, ids.py
  tests/unit/ property/ integration/ scenarios/
```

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
| Root `docker-compose.yml`, root `.env.example`, root `.gitignore` | Backend |
| `.kiro/steering/*` | Backend (partner proposes edits) |
| `.kiro/specs/mmss-backend/`, backend hooks (`backend-tests`, `contract-sync`) | Backend |
| `.kiro/skills/` backend skills: `mmss-fastapi`, `mmss-pydantic-contracts`, `mmss-database-jobs`, `mmss-video-pipeline`, `mmss-detection-tracking`, `mmss-zones-events`, `mmss-llm-agents`, `mmss-backend-testing`, `mmss-docker-compose` | Backend |
| `documentation/technical/*.md`, `documentation/quality/TESTING_STRATEGY.md`, root `AGENTS.md` | Backend |
| `frontend/**` (including `frontend/Dockerfile`, `frontend/.gitignore`) | Frontend (partner) |
| `.kiro/specs/mmss-frontend/`, frontend hooks (`frontend-checks`) | Frontend |
| `.kiro/skills/` frontend skills: `mmss-nextjs-app`, `mmss-api-client`, `mmss-video-overlay`, `mmss-ui-design`, `mmss-frontend-testing` | Frontend |
| Root `README.md`, `documentation/KIRO_WRITEUP.md`, `documentation/product/DEMO_SCENARIOS.md` | Frontend |
| `.kiro/hooks/safety-language-check` | Shared (either may edit after telling the other) |
| `.kiro/skills/mmss-safety-review`, `.kiro/skills/mmss-team-workflow` | Shared (either may edit after telling the other) |

## Push rules

1. Run `git pull --rebase` before every push.
2. Keep commits small: one task step each.
3. Never commit `.env` or secrets.
4. After the M0 contract freeze (Nov 9), contract changes are additive only.
5. A breaking contract change requires telling the partner first and regenerating `contracts/openapi.json` in the same commit.
