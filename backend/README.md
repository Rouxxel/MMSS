# MMSS backend

FastAPI service and worker for MMSS (Multi Model Security System), a video intelligence simulator. It turns a video or an authorized camera stream into anonymous tracks, structured events and candidate incidents, then runs a fixed set of runtime agents that explain each incident for a human reviewer.

The backend supports human decisions. It never identifies people, never infers intent and never acts on its own. See `documentation/quality/SAFETY_AND_PRIVACY.md`.

## What runs where

| Process | Entry point | Job |
| --- | --- | --- |
| API | `main.py` | REST endpoints, upload, video streaming, frames, reviews. Never runs detection. |
| Worker | `worker.py` | Claims jobs from Postgres. Redacts each upload into the stored video (`prepare_video`), runs the video pipeline (`analyze_run`) and the agent workflow (`investigate_incident`). |
| Postgres | Compose service `db` | State and the job queue. |

## Layout

```text
backend/
  main.py  worker.py                 entry points (start from backend/)
  alembic.ini  src/resources/db/migrations/   database migrations
  config/detector_bank.json          detector adapters, schedules, class mapping
  scripts/                           export_openapi, download_weights, benchmarks, evaluate_llm
  src/
    api_endpoints/routers/           one router per resource (config-driven prefixes and limits)
    services/                        business logic called by routers
    models/                          Pydantic contracts (source of truth)
    resources/db/  resources/storage/   SQLAlchemy models, frame store
    video/  redaction/  perception/  frame sources, face and plate blur, detectors, tracking
    zones/  events/  incidents/      pure logic: geometry, event engine, incident rules, priority policy
    investigation/                   pure logic: timeline, evidence selection, report builder
    orchestration/  agents/  llm/    agent workflow, agents and prompts, model client and validator
    jobs/  pipeline/                 job queue, run analysis
    utils/  core_specs/              logging, rate limits, errors, settings
  tests/                             unit, property, integration
```

`zones/`, `events/`, `incidents/` and `investigation/` do no I/O and never import `llm/`. A test enforces this.

## Run it

### With Docker (whole stack)

From the repository root:

```bash
docker compose up --build db api worker
```

The API is published on `http://127.0.0.1:8080` (docs at `/api/docs`). The first build downloads about 370 MB of model weights into the image; later builds reuse them. Ports bind to `127.0.0.1` only because the API has no authentication by default.

### Locally (for backend work)

One command sets everything up. It needs Python 3.12 and a running Docker (for the test database). From `backend/`:

```bash
./start.sh --setup-only        # macOS / Linux
```

```bat
start.bat --setup-only         :: Windows (cmd or PowerShell)
```

Setup creates `venv`, installs `requirements-dev.txt` (CPU-only PyTorch; the first run downloads 1-2 GB), keeps only the headless OpenCV build, copies `.env.example` to `.env` if there is no `.env` yet (an existing `.env` is left alone), downloads the face model and the person detector into `models/`, starts the `db-test` Postgres on `127.0.0.1:55432` (`docker compose --profile test up -d db-test` from the repository root) and runs `alembic upgrade head`. Each step is skipped when it is already done: dependencies are reinstalled only when `requirements.txt` or `requirements-dev.txt` change (their hash is stored in `venv/.requirements.sha`), and weights that are already in `models/` are not downloaded again. A second run finishes in seconds. If Docker is not running, the script says so and exits with an error.

`--setup-only` stops after setup, which is what you want for tests:

```bash
./start.sh --setup-only && venv/bin/python -m pytest -q        # macOS / Linux
```

```bat
start.bat --setup-only && venv\Scripts\python -m pytest -q     :: Windows
```

Without the flag, the script runs the same setup and then asks what to start: the API (`python main.py`, on `http://127.0.0.1:8000`), the worker (`python worker.py`, in a second terminal), the tests, or the whole stack with Docker Compose.

The manual steps, if you prefer them:

```bash
cp .env.example .env                      # review the values
python -m venv venv && source venv/bin/activate    # Windows: venv\Scripts\activate
pip install -r requirements-dev.txt
pip uninstall -y opencv-python && pip install --force-reinstall --no-deps opencv-python-headless==5.0.0.93
python scripts/download_weights.py --dest models                # face model
python scripts/download_weights.py --dest models --detector     # person detector
docker compose --profile test up -d db-test                     # Postgres on 127.0.0.1:55432 (repo root)
alembic upgrade head
python main.py        # API on http://127.0.0.1:8000
python worker.py      # in a second terminal
```

## Configuration

All settings come from environment variables, read from `backend/.env` (see `.env.example` for every variable with its default). Fixed pipeline constants and route settings are in `src/core_specs/configuration/config_file.json`. Secrets (`LLM_API_KEY`, `VLM_API_KEY`, `MMSS_ACCESS_TOKEN`, `MMSS_SECRET_KEY`) are only ever read from the environment and are never logged.

The text model (`LLM_ENABLED`), the vision-language model (`VLM_ENABLED`), live sources (`LIVE_ENABLED`) and the alert webhook are off by default. With everything off nothing leaves the machine and reports are built from fixed templates.

## Live mode (optional, off by default)
Live mode analyzes a camera stream you own or are authorized to use. It needs all three of `LIVE_ENABLED=true`, `MMSS_ACCESS_TOKEN` and `MMSS_SECRET_KEY` (a Fernet key: `python -c "from cryptography.fernet import Fernet; print(Fernet.generate_key().decode())"`); otherwise the source and live endpoints return `live-disabled`. With a token set, every route except health and auth needs the cookie from `POST /api/auth/login`. This gate protects one person on one machine. It does not make internet exposure safe.

- Stream URLs are stored encrypted and returned masked (`rtsp://***@host/path`). Adding a source requires the authorization confirmation.
- Raw frames stay in memory. The live view serves only the latest redacted frame. While no incident is open nothing is written to disk; when one opens, the redacted pre-roll (`LIVE_PREROLL_SECONDS`) is stored as evidence. A daily sweep deletes live runs older than `RETENTION_DAYS`.
- Analysis that is slower than the camera drops frames instead of building a delay. On a CPU-only Docker setup expect well under the sampling rate; lower `sampling_fps` or use the Nano detector.

Test without a camera (development profile): a local MediaMTX server plus FFmpeg looping a clip you are allowed to use.

```bash
RTSP_SIM_CLIP_DIR=./sample-videos RTSP_SIM_CLIP=demo.mp4 docker compose --profile rtsp-sim up -d rtsp-sim rtsp-sim-feed
# add a source with URL rtsp://rtsp-sim:8554/demo (inside the stack) or rtsp://127.0.0.1:8554/demo (from the host)
```

## API contract

FastAPI generates the schema. Export it for the frontend after any model or route change:

```bash
python scripts/export_openapi.py          # writes ../contracts/openapi.json
```

A test fails when `contracts/openapi.json` is out of date. Error responses follow RFC 9457 `application/problem+json`; the error types are listed in `documentation/technical/API.md`.

## Tests and quality

```bash
python -m pytest -q                       # default run: excludes the slow and llm markers
python -m pytest -m slow -q               # real model smoke tests (need the weights)
python -m pylint src --rcfile=.pylintrc
```

Database tests use the Postgres test database and are skipped when it is not reachable. Property tests use Hypothesis for the invariants listed in `documentation/technical/DATA_CONTRACTS.md`.

## Models and licenses

Weights are downloaded at build time, verified by SHA-256 and never committed. `MODEL_LICENSES.md` lists each model, its source and its license. Faces and license plates are blurred before any frame is stored, served or analyzed by anything other than the in-memory general detector. An uploaded video is kept only until the `prepare_video` job has redacted every frame into `redacted.webm` (WebM/VP8); the raw upload is then always deleted, so no unredacted video stays at rest. Playback, analysis and evidence use only the redacted copy. Redaction cannot be turned off.

## More documentation

`documentation/` at the repository root holds the product requirements, architecture, API, data contracts, agent design, safety and privacy rules, and the implementation plan.
