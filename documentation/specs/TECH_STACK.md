# Tech Stack & Verification Commands

Baseline written on 2026-12-20 from manifests, Compose, and a verified run. Rationale, licensing, benchmarks, and the full environment-variable table live in [`documentation/technical/TECH_STACK.md`](../technical/TECH_STACK.md); this file is the short, command-first view for day-to-day work.

## 1. Stack & Key Dependencies
- **Language / Runtime:** Python 3.12 (`python:3.12-slim` image). No frontend code exists yet; the planned frontend is Next.js + TypeScript ([`IMPLEMENTATION_PLAN_FRONTEND.md`](../plans/IMPLEMENTATION_PLAN_FRONTEND.md), all phases open).
- **Framework & Libraries** (pinned in `backend/requirements.txt`):
  - API: FastAPI 0.135.3, Starlette 1.0.0, Uvicorn 0.34.3, Pydantic 2.11.4, pydantic-settings 2.15.0, slowapi 0.1.9, python-multipart 0.0.33.
  - Data: SQLAlchemy 2.1.8, Alembic 1.20.1, psycopg[binary] 3.3.8, python-ulid 4.1.0.
  - Vision: opencv-python-headless 5.0.0.93, numpy 2.5.4, shapely 2.2.0, torch 2.15.0+cpu, torchvision 0.29.2+cpu, rfdetr 1.12.0, supervision 0.31.5, trackers 2.7.0 (ByteTrack). Face redaction uses YuNet (ONNX, downloaded by `scripts/download_weights.py`).
  - Models: openai 3.48.0 as an OpenAI-compatible client for the optional text LLM and VLM (off by default; configured provider is Nebius AI Studio, see technical TECH_STACK section 3.7).
  - Dev (`backend/requirements-dev.txt`): pytest 9.2.0, hypothesis 6.170.15, pytest-cov 7.1.0, httpx 0.28.1, pylint 4.1.3.
- **Database / Infra:** PostgreSQL 17 (state and the job queue), Docker Compose (`db`, `api`, `worker`, plus `db-test`, `rtsp-sim`, `rtsp-sim-feed` profiles). CPU only. All ports bind to `127.0.0.1`. No hosting. CI: GitHub Actions `.github/workflows/ci.yml` runs backend pylint and pytest against Postgres 17 on pushes to `main` and on pull requests.

## 2. Canonical CLI Commands
All backend commands run from `backend/` unless stated. Verified 2026-12-20 unless marked.

- **Install / set up (one command, idempotent):** Windows `start.bat --setup-only`, macOS/Linux `./start.sh --setup-only` (from `backend/`). It creates `venv`, installs `requirements-dev.txt` (with the headless OpenCV swap), copies `.env.example` to `.env` only if missing, downloads the face and detector weights, starts `db-test`, and runs `alembic upgrade head`. A second run skips everything already done.
- **Run stack:** `docker compose up --build db api worker` (repo root). API on `http://127.0.0.1:8080`, docs at `/api/docs`. A cold `--no-cache` build took about 32 minutes (technical TECH_STACK section 3.6.2).
- **Build / Typecheck:** no type checker is configured. The image build (`docker compose build api`) is the build step.
- **Lint / Format:** `python -m pylint src --rcfile=.pylintrc` — target score 9.9 or higher; measured **9.98/10**. No formatter is configured.
- **Test database (needed by integration tests):** `docker compose --profile test up -d db-test` (repo root; Postgres on `127.0.0.1:55432`). If it is down, DB tests **skip** instead of failing — check the skip count.
- **Test (Single File/Slice):** `python -m pytest tests/unit/test_geometry.py -q`
- **Test (Full Suite):** `python -m pytest` — `pytest.ini` applies `-m "not slow and not llm"`. Measured 2026-12-20 after Milestone 1: 366 passed, 0 failed with weights downloaded (local venv); 364 passed, 2 skipped (weights not downloaded), 0 failed in CI.
- **Real-footage tests:** `MMSS_TEST_CLIP=path/to/people-walking.mp4 python -m pytest -m slow tests/integration/test_phase8_real_footage.py` (not run during onboarding).
- **LLM evaluation:** `python scripts/evaluate_llm.py` (needs `LLM_ENABLED=true` and a real key; marker `llm`; not run during onboarding).
- **Contract export:** `python scripts/export_openapi.py` regenerates `contracts/openapi.json`; `tests/unit/test_api_basics.py::test_openapi_snapshot_is_current` fails when it is stale.
- **ML eval tests:** `cd ml/eval && python -m pytest` (14 unit tests, no model or data needed; not run during onboarding).
- **Tests without a local venv (fallback):** start `db-test`, then run pytest inside a throwaway `mmss-api:latest` container on the `mmss_default` network with `TEST_DATABASE_URL=postgresql+psycopg://mmss:mmss@db-test:5432/mmss_test`, copying `backend/`, `contracts/`, and `scenarios/` into the container and installing only pytest, hypothesis, and httpx there.

## 3. Frontend (planned) — dependency spike 2026-12-20
A throwaway `create-next-app` project with the full planned stack was installed, built, linted, typechecked, and ran a Vitest + fast-check test (all exit 0). Pin these exact versions (each published at least 7 days before 2026-12-20):

- **Runtime:** Node 26.15.0 (installed LTS line), npm 11.6.2. On Windows in Git Bash call `npm.cmd` / `npx.cmd` (plain `npm` resolves to a broken path).
- **App:** next 16.5.1, react 19.3.1, react-dom 19.3.1, typescript 5.9.3, tailwindcss 4.3.3 (CSS `@theme`, v4 style), eslint 10.17.0, eslint-config-next 16.5.1, prettier 3.10.2.
- **UI:** shadcn CLI (`npx shadcn@latest init -d`, components: button badge card dialog table tabs tooltip select progress skeleton input label), lucide-react 1.91.0.
- **Data:** @tanstack/react-query 5.108.7, zod 4.6.7, openapi-typescript 7.13.0 (generates `lib/api/schema.ts` from `../contracts/openapi.json` cleanly).
- **Tests:** vitest 5.1.2, @vitejs/plugin-react 6.3.1, jsdom 31.3.0, @testing-library/react 16.3.3, @testing-library/jest-dom 8.0.0, @testing-library/user-event 14.6.15, fast-check 4.11.0 (5.x was too new), msw 3.0.10, @playwright/test 1.66.0.

Findings:
- `create-next-app` pins `@types/node@^20`, which conflicts with vitest 5 (`^22 || >=24`): use `@types/node@^26`.
- `tsc --noEmit` fails with `Cannot find name 'LayoutProps'` until Next generates route types: run `next typegen` (or `next build`) before `tsc`. The `typecheck` script must be `next typegen && tsc --noEmit`.
- Running two `npx` commands concurrently can fail with `npm error ECOMPROMISED Lock compromised`: run them sequentially (`npm cache verify` clears it).

Planned frontend commands (from `frontend/`): `npm ci`, `npm run dev`, `npm run build`, `npm run lint`, `npm run typecheck`, `npm test` (Vitest), `npm run gen:api`, `npm run e2e` (Playwright).
