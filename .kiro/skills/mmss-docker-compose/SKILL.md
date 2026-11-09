---
name: mmss-docker-compose
description: "How to package and run MMSS with Docker Compose. Use when editing the root docker-compose.yml, backend DOCKERFILE, frontend Dockerfile, .env.example, healthchecks, volumes, CPU-only PyTorch images, model weights at build time, localhost port binding, the api migration step, the worker service, or when fixing startup order, permission, or offline-demo problems."
---

# Docker Compose in MMSS

Targets: `docker compose up` works on Windows (Docker Desktop with WSL2), macOS, and Linux without a GPU (NFR-9), and the demo runs offline (NFR-10). Env variables: `documentation/technical/TECH_STACK.md` section 5.2. Security: `documentation/technical/ARCHITECTURE.md` section 12.

## Services

```yaml
services:
  db:
    image: postgres:17
    environment:
      POSTGRES_DB: mmss
      POSTGRES_USER: mmss
      POSTGRES_PASSWORD: ${POSTGRES_PASSWORD:-mmss}
    volumes: [mmss-db:/var/lib/postgresql/data]
    healthcheck:
      test: ["CMD-SHELL", "pg_isready -U mmss -d mmss"]
      interval: 5s
      timeout: 3s
      retries: 10

  api:
    build: { context: ./backend, dockerfile: DOCKERFILE }
    env_file: .env
    environment: { HOST: 0.0.0.0 }
    ports: ["127.0.0.1:8000:8000"]
    volumes: [mmss-data:/data]
    depends_on: { db: { condition: service_healthy } }
    healthcheck:
      test: ["CMD", "curl", "-f", "http://localhost:8000/api/health"]
      interval: 10s
      timeout: 5s
      retries: 10
      start_period: 30s

  worker:
    build: { context: ./backend, dockerfile: DOCKERFILE }
    command: ["python", "worker.py"]
    env_file: .env
    volumes: [mmss-data:/data]
    depends_on: { api: { condition: service_healthy } }

  web:
    build: { context: ./frontend, args: { API_ORIGIN: "http://api:8000" } }
    ports: ["127.0.0.1:3000:3000"]
    depends_on: [api]

volumes: { mmss-db: {}, mmss-data: {} }
```

Rules:

- Publish ports with the `127.0.0.1:` prefix. The database port is never published.
- `api` and `worker` use the same image. Only `api` runs migrations. `worker` waits for `api` to be healthy.
- The shared data volume is a named volume, not a Windows bind mount (bind mounts on WSL2 are slow and have permission quirks).
- `web` is added only after the frontend owner commits `frontend/Dockerfile`. Keep it commented out until then.

## Template changes needed in `backend/DOCKERFILE`

The template was written for a single-service API. Adjust these (B1 and B7):

| Template behavior | Change |
| --- | --- |
| `HEALTHCHECK` calls `http://localhost:8000/` | Point it at `/api/health`, or keep a root route. The root route moves in B1. |
| `CMD ["python", "main.py"]` | For `api`: run migrations first, for example `CMD ["sh", "-c", "alembic upgrade head && python main.py"]`. The worker overrides `command`. |
| Runs as non-root `appuser` | Create `/data` and give it to `appuser` before `USER appuser`: `RUN mkdir -p /data && chown appuser:appuser /data`. A new named volume copies that ownership. |
| `config_file.json` sets `network.host` to `0.0.0.0` | Add an env override in `settings.py`: `HOST` defaults to `127.0.0.1`, and Compose sets `HOST=0.0.0.0` inside the container. Running `python main.py` locally must not listen on the LAN (NFR-8). |
| Copies the whole context | Add `.dockerignore` entries: `logs/`, `__pycache__/`, `.env`, `.hypothesis/`, `tests/`, `sample-videos/`, `.git`. |

If an OpenCV or PyTorch import fails with a missing shared library, add the specific `apt-get install` package to the runtime stage. Do not add a pile of packages up front.

## CPU-only PyTorch

- First line of `backend/requirements.txt`: `--extra-index-url https://download.pytorch.org/whl/cpu`.
- Pin exact `torch` and `torchvision` versions.
- Verify in the image: `python -c "import torch; print(torch.cuda.is_available(), torch.version.cuda)"` prints `False None`.
- Expect a large image and a slow first build. Write the size and build time in the README for judges.

## Model weights at build time

- Add a script (for example `scripts/download_weights.py`) that instantiates the chosen RF-DETR model once, then run it in a `RUN` step.
- Confirm the weights land in a path that belongs to the image (not a volume, not a different user's home).
- Prove it: build, then run the stack with the network disabled, and process the demo clip.

## Environment

- `backend/.env.example` lists every backend variable with safe defaults and no secrets. `backend/.env` is ignored by git. The frontend keeps its own `frontend/.env.local.example` if it needs one. There is no root `.env.example`.
- `LLM_ENABLED=false` by default. `LLM_API_KEY` stays empty in the example file.
- Compose reads `.env` for `${VAR}` substitution and `env_file:` passes it to containers. Do not put real keys in `docker-compose.yml`.
- `DATA_DIR=/data` inside containers.

## Day-to-day commands

```text
docker compose up --build db api worker       build and start the backend
docker compose logs -f worker                 follow worker logs
docker compose exec api alembic upgrade head  run migrations by hand
docker compose down                           stop, keep data
docker compose down -v                        stop and delete data (videos, database)
```

`down -v` deletes the data volumes. Say so in the README (SAFETY_AND_PRIVACY section 5.2).

## Offline demo checklist

- [ ] Images built beforehand. No downloads at runtime (weights are in the image).
- [ ] `LLM_ENABLED=false` works with the network off.
- [ ] Frontend fonts and assets are local. No CDN links.
- [ ] `NEXT_TELEMETRY_DISABLED=1` is set in the web image.
- [ ] `docker compose up` from a clean checkout starts everything and `/api/health` reports `db: ok`.

## Pitfalls

- Starting the worker before migrations finish. Use the `api` healthcheck.
- The healthcheck failing because `curl` is not in the runtime image. The template installs it. Keep it.
- Healthcheck passing while the worker is dead. `/api/health` reports `worker_heartbeat_age_seconds`; the Overview page should surface a stale value.
- Forgetting `127.0.0.1:` in `ports`, which exposes the unauthenticated API to the network.
- Mounting the project directory into the container for development and leaking `.env` or videos into the image build context.

## v0.2 additions

- **Worker** needs the face model and detector weights in the image (`scripts/download_weights.py`, SHA-256 checked). Add the model directory (for example `/models`) to the image and set `FACE_MODEL_PATH`.
- **Environment:** the new variables are in TECH_STACK section 5.2. `backend/.env.example` lists them with safe defaults: `LIVE_ENABLED=false`, `VLM_ENABLED=false`, empty `ALERT_WEBHOOK_URL`, empty `MMSS_ACCESS_TOKEN` and `MMSS_SECRET_KEY`, `RETENTION_DAYS=7`. Never commit real values.
- **Live profile:** services `rtsp-sim` (MediaMTX) and `rtsp-feed` (FFmpeg looping a clip into it) behind `profiles: ["dev"]`, started with `docker compose --profile dev up`. Pin image tags. Publish ports on `127.0.0.1` only.
- **Camera access from containers:** the worker must reach the camera network. On Docker Desktop for Windows or macOS, containers reach LAN IPs through the host network stack, but multicast discovery does not work (and we do not use discovery). If the camera is not reachable, test with the host's IP and check the firewall.
- **Webhook and models:** outbound calls leave the worker container. No new published ports are needed.
- **Resources:** several detectors plus redaction need more CPU and RAM. Set `deploy.resources.limits` only after measuring. Document the minimum machine in the README.
- **Health:** `/api/health` also reports `live_enabled`, `redaction` readiness (face model loaded), and worker heartbeat age.
- **Offline check:** with `VLM_ENABLED=false`, `LLM_ENABLED=false`, and no webhook, run with the network disabled and confirm nothing fails.
