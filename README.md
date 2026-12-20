<div align="center">

# MMSS: Multi Model Security System

**From seeing objects to understanding situations.**

An agentic video intelligence platform that turns video into structured events, explainable incidents, and evidence-backed reports for a human operator.

[![License: MIT](https://img.shields.io/github/license/peresramirez/MMSS?style=for-the-badge&color=22c55e)](LICENSE)
[![Last commit](https://img.shields.io/github/last-commit/peresramirez/MMSS?style=for-the-badge&color=3b82f6)](https://github.com/peresramirez/MMSS/commits)
[![Hackathon](https://img.shields.io/badge/Kiroween-2026-f97316?style=for-the-badge)](documentation/BLUEPRINT.md)

[![Python](https://img.shields.io/badge/Python-3.12+-3776AB?style=flat-square&logo=python&logoColor=white)](backend)
[![FastAPI](https://img.shields.io/badge/FastAPI-009688?style=flat-square&logo=fastapi&logoColor=white)](backend)
[![PostgreSQL](https://img.shields.io/badge/PostgreSQL-17-4169E1?style=flat-square&logo=postgresql&logoColor=white)](docker-compose.yml)
[![PyTorch](https://img.shields.io/badge/PyTorch-CPU-EE4C2C?style=flat-square&logo=pytorch&logoColor=white)](documentation/technical/TECH_STACK.md)
[![OpenCV](https://img.shields.io/badge/OpenCV-headless-5C3EE8?style=flat-square&logo=opencv&logoColor=white)](documentation/technical/TECH_STACK.md)
[![Docker](https://img.shields.io/badge/Docker-Compose-2496ED?style=flat-square&logo=docker&logoColor=white)](docker-compose.yml)
[![Privacy](https://img.shields.io/badge/Privacy-faces%20%26%20plates%20blurred-ef4444?style=flat-square)](documentation/quality/PRIVACY_REDACTION.md)
[![LLM](https://img.shields.io/badge/LLM-optional%20%C2%B7%20off%20by%20default-8b5cf6?style=flat-square)](documentation/technical/RUNTIME_AGENTS.md)

[Overview](#overview) ·
[Architecture](#architecture) ·
[How it works](#how-it-works) ·
[Quick start](#quick-start) ·
[Configuration](#configuration) ·
[Documentation](#documentation)

</div>

---

## Overview

Traditional video analytics answers *what is visible and where*. MMSS answers the harder questions:

- What happened over time, and which events are related?
- Did a sequence of events meet a predefined safety condition?
- Why was an alert raised, and what video evidence supports it?
- What should a human operator review first?

MMSS processes video with local computer vision, converts detections into events, and runs a small team of specialist agents that produce findings, a review priority, and an incident report. It does **not** judge intent or make autonomous security decisions. It reports observable events, shows evidence, and states uncertainty.

### Key features

| | Feature | Details |
| --- | --- | --- |
| 🎯 | **Detector bank** | RF-DETR detectors for people, animals, vehicles, and specialist candidates, with ByteTrack anonymous tracking |
| 🧭 | **Zone rules** | Restricted entry and prolonged presence, with configurable dwell thresholds |
| 🕵️ | **Runtime agents** | Vision, Behavior, Risk, Investigator, and Visual Verification agents |
| 📋 | **Explainable reports** | Timeline, evidence frames, priority basis, and listed uncertainties |
| 🔒 | **Privacy by default** | Faces and license plates are blurred in memory before anything is stored, shown, or sent. Fail-closed, cannot be disabled |
| 🧱 | **Works without an LLM** | Every agent has a deterministic core and template fallback. Models are optional |
| 🖥️ | **CPU friendly** | Runs on a laptop with Docker, no GPU needed |

---

## Architecture

![MMSS system architecture](documentation/assets/architecture.svg)

| Component | Role |
| --- | --- |
| **API** (`FastAPI`) | REST endpoints, OpenAPI contract, validation, rate limiting |
| **Worker** | Long-running analysis outside the API process, driven by a PostgreSQL job table |
| **PostgreSQL** | Sessions, runs, detections, events, incidents, findings, reviews, and the job queue |
| **Pipeline** | Redaction, detection, tracking, event generation, rule evaluation |
| **Agents** | Specialist analysis with grounded, validated narrative text |
| **Frontend** | Operator dashboard, planned (Next.js + TypeScript); see the [frontend plan](documentation/plans/IMPLEMENTATION_PLAN_FRONTEND.md) |

---

## How it works

### Detection and escalation

![Detection and escalation ladder](documentation/assets/pipeline.svg)

1. Frames are sampled and **redacted** first.
2. A **detector bank** runs locally on every sampled frame.
3. Objects are **tracked** and confirmed over *k of m* frames to reduce false alarms.
4. **Rules** turn tracks into events and incidents (zone entry, dwell, candidates).
5. Candidates are **verified** by a second-opinion detector and, optionally, a vision-language model on blurred crops.
6. A fixed **policy table** (`policy-v2`) sets review priority and raises an alert to the operator.
7. A **human** reviews and decides.

### Runtime agents

![Runtime agents](documentation/assets/agents.svg)

| Agent | Deterministic core | Optional model layer |
| --- | --- | --- |
| Vision Analysis | Track coverage, gaps, confidence, boundary proximity | None |
| Visual Verification | Second-opinion detector on a redacted crop | VLM description and verdict |
| Behavior Analysis | Event-pattern match against the triggered rule | LLM explanation |
| Safety and Risk | Priority from the policy table | LLM explanation of the basis |
| Incident Investigator | Timeline, evidence frames, report | LLM summary paragraph |

> [!IMPORTANT]
> No model can change a priority, timestamp, track ID, rule result, alert text, or evidence list. A model verdict is an input to a fixed policy table and can never create or dismiss an incident. All generated text passes a grounding validator, with template fallback on failure. Details in [RUNTIME_AGENTS.md](documentation/technical/RUNTIME_AGENTS.md).

---

## Quick start

### Prerequisites

- Docker and Docker Compose
- About 4 GB free disk for images and model weights

### Run the stack

```bash
git clone https://github.com/peresramirez/MMSS.git
cd MMSS
cp backend/.env.example backend/.env   # review values; never commit .env
docker compose up --build db api worker
```

| Service | URL |
| --- | --- |
| API | http://127.0.0.1:8080 |
| Swagger UI | http://127.0.0.1:8080/api/docs |
| Health check | http://127.0.0.1:8080/api/health |

All ports bind to `127.0.0.1` only. The MVP has no authentication, so do not expose it to a network.

### Run the backend tests

```bash
docker compose --profile test up -d db-test
cd backend
pip install -r requirements.txt -r requirements-dev.txt
pytest
```

A sample scenario lives in [`scenarios/warehouse-demo.json`](scenarios/warehouse-demo.json). See [DEMO_SCENARIOS.md](documentation/product/DEMO_SCENARIOS.md) for the walkthrough.

---

## Configuration

Copy [`backend/.env.example`](backend/.env.example) to `backend/.env`. Common settings:

| Variable | Default | Purpose |
| --- | --- | --- |
| `DEFAULT_SAMPLING_FPS` | `5` | Frames analysed per second |
| `DEFAULT_CONFIDENCE_THRESHOLD` | `0.40` | Minimum detector confidence |
| `CONFIRM_K` / `CONFIRM_M` | `3` / `5` | Temporal confirmation window |
| `INFERENCE_MAX_WIDTH` | `640` | Frame width used for inference |
| `MAX_UPLOAD_MB` | `500` | Upload size limit |
| `LLM_ENABLED` | `false` | Enable LLM narratives (nothing leaves the machine when false) |
| `VLM_ENABLED` | `false` | Enable vision-language verification on redacted crops |
| `LIVE_ENABLED` | `false` | Enable live camera sources |
| `ALERT_WEBHOOK_URL` | empty | Optional operator-owned webhook |
| `RETENTION_DAYS` | `7` | Retention for live-source data |

---

## Safety and privacy

- **Observable events only.** No identity, intent, or emotion inference. No facial recognition.
- **Neutral language.** Prohibited terms are blocked in generated text.
- **Operator-only alerts.** No emergency calls, sirens, or locks.
- **Live cameras** are for sources you own or are authorized to use. No discovery or scanning.
- Automated detection is imperfect, and every result is a prompt for human review.

See [SAFETY_AND_PRIVACY.md](documentation/quality/SAFETY_AND_PRIVACY.md) and [PRIVACY_REDACTION.md](documentation/quality/PRIVACY_REDACTION.md).

---

## Repository layout

```text
MMSS/
├── backend/          FastAPI app, pipeline, perception, redaction, agents, jobs
├── contracts/        Exported OpenAPI contract
├── scenarios/        Demo scenario definitions
├── documentation/    Product, technical, quality, and planning docs
└── docker-compose.yml
```

---

## Documentation

| Area | Start here |
| --- | --- |
| Product | [PRD](documentation/product/PRD.md) · [Roadmap](documentation/product/ROADMAP.md) · [Demo scenarios](documentation/product/DEMO_SCENARIOS.md) |
| Technical | [Architecture](documentation/technical/ARCHITECTURE.md) · [Tech stack](documentation/technical/TECH_STACK.md) · [Data contracts](documentation/technical/DATA_CONTRACTS.md) · [API](documentation/technical/API.md) · [Detection pipeline](documentation/technical/DETECTION_PIPELINE.md) · [Live sources](documentation/technical/LIVE_SOURCES.md) |
| Quality | [Safety and privacy](documentation/quality/SAFETY_AND_PRIVACY.md) · [Redaction](documentation/quality/PRIVACY_REDACTION.md) · [Testing](documentation/quality/TESTING_STRATEGY.md) |
| Agents | [RUNTIME_AGENTS.md](documentation/technical/RUNTIME_AGENTS.md) |
| Plans | [Backend](documentation/plans/IMPLEMENTATION_PLAN_BACKEND.md) · [Frontend](documentation/plans/IMPLEMENTATION_PLAN_FRONTEND.md) |

Full index: [documentation/README.md](documentation/README.md).

---

## License

Released under the [MIT License](LICENSE). Model weights may carry their own terms; see [MODEL_LICENSES.md](backend/MODEL_LICENSES.md).
