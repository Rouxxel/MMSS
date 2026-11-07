# MMSS Development Roadmap

| Field | Value |
| --- | --- |
| Document version | 0.1 (draft) |
| Last updated | 2026-11-07 |
| Deadline | 2026-12-04, 2:00 PM Pacific Time (Devpost submission) |
| Related | [PRD.md](PRD.md), [TESTING_STRATEGY.md](../quality/TESTING_STRATEGY.md), [DEMO_SCENARIOS.md](DEMO_SCENARIOS.md) |

The phases follow the blueprint. Two changes: the riskiest technical unknowns (CPU detection speed and LLM structured output) are tested in Phase 1 instead of later, and a thin end-to-end path is built before any screen is polished.

---

## Phase 1: Foundation and spikes (Nov 7 to Nov 11)

| Work | Notes |
| --- | --- |
| Repository setup: `backend/`, `frontend/`, `docker-compose.yml`, `.env.example` | License already MIT. |
| Kiro: spec (`.kiro/specs/mmss/`), steering files, first hooks | Steering summarizes PRD, ARCHITECTURE, SAFETY_AND_PRIVACY, DATA_CONTRACTS. |
| **Spike A: detection speed** | Run RF-DETR Nano and Small on CPU on a 1080p clip inside Docker on the demo laptop. Measure frames per second at inference widths 640 and 960. Decide default model, `INFERENCE_MAX_WIDTH`, and `DEFAULT_SAMPLING_FPS`. Confirm the checkpoint license. |
| **Spike B: tracking** | ByteTrack (`trackers`) on Spike A detections. Check ID stability on a walk-through clip. |
| **Spike C: LLM** | Call the chosen OpenAI-compatible model with a JSON schema. Confirm structured output support, latency, and cost. |
| Pydantic contracts for Session, Video, Zone, Run, Event | From [DATA_CONTRACTS.md](../technical/DATA_CONTRACTS.md). |
| FastAPI app, Postgres, Alembic, session CRUD | |
| Next.js shell with navigation and dark theme | |
| Record first demo footage | Needed by Phase 2. |

**Milestone:** `docker compose up` starts all services. A user can create and list sessions. Spike results are written into [TECH_STACK.md](../technical/TECH_STACK.md) and NFR-1 is confirmed or adjusted.

## Phase 2: Video processing (Nov 12 to Nov 17)

| Work | Notes |
| --- | --- |
| Upload with validation, metadata probe, video streaming with Range | |
| Job table and worker with `analyze_run` | Heartbeat and crash sweep included from the start. |
| Sampler, frame store, detector, tracker, detections persistence | |
| Zone geometry and zone state machine, with property tests P-1 to P-4 | |
| Event emitter and `/events?after_sequence=` | |
| Workspace: player, overlay canvas, preset zone, progress, live event list | Zone editor can follow in Phase 4 if needed; the preset is the fallback. |

**Milestone:** upload the demo clip, run analysis, and see boxes, track IDs, and zone events in the UI.

## Phase 3: Event intelligence (Nov 18 to Nov 23)

| Work | Notes |
| --- | --- |
| Incident rules, dedup, closure, `investigate_incident` jobs | |
| Orchestrator with step failure rules | |
| Vision, Behavior, Risk, Investigator deterministic cores and templates | Complete workflow works with the LLM off first. |
| LLM client, StubClient, grounding validator, prompts | Property tests P-10 and P-11. |
| Evidence frame annotation and report builder | |
| Incident list in the workspace; basic incident detail page | |

**Milestone:** the demo clip produces a complete incident with findings, priority, evidence, and report, both with the LLM on and off. Scripted scenarios S-1 to S-8 pass.

## Phase 4: Product experience (Nov 24 to Nov 29)

| Work | Notes |
| --- | --- |
| Zone editor on paused frame | |
| Incident Center with filters | |
| Investigation view with provenance labels, evidence viewer, review controls | |
| Overview dashboard, Event Timeline page, Settings page | |
| Run selector and re-run flow | Needed for the threshold variation in the demo. |
| Markdown report download (Should) | |
| Error states, empty states, loading states | |
| Real-video scenario tests | |

**Milestone:** the full demo walkthrough in [DEMO_SCENARIOS.md](DEMO_SCENARIOS.md) works without workarounds.

**Stretch work** (only after this milestone): multiple zones, vehicle or animal classes, run comparison, more presets.

## Phase 5: Finalization (Nov 30 to Dec 4)

| Work | Notes |
| --- | --- |
| Bug fixing only; feature freeze on Nov 30 | |
| Demo reliability checklist | [DEMO_SCENARIOS.md](DEMO_SCENARIOS.md) section 5. |
| README: setup, testing, data storage and deletion, limitations, model and video licenses | |
| Verify the repository is public, the MIT license is visible, and `.kiro/` is committed | |
| Kiro write-up: which specs, steering files, and hooks were used, with examples | Only features actually used. |
| Record and upload the 3-minute demo video | Aim to finish by Dec 2. |
| Submit on Devpost | Aim for Dec 3. Do not wait for Dec 4. |

**Milestone:** submission complete before 2026-12-04, 2:00 PM PT.

## Cut list (if behind schedule)

Cut in this order, from the bottom of the value list up:

1. Event Timeline page across sessions (the workspace timeline remains).
2. Settings page.
3. Markdown download.
4. Zone editor (use presets only).
5. LLM narratives (templates only; the architecture still shows where the LLM fits).

Never cut: upload, detection, tracking, events, incident creation, agent findings, evidence frames, report, human review, deletion.