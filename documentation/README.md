# MMSS Documentation

| Document | Contents |
| --- | --- |
| [mmss_project_blueprint.md](mmss_project_blueprint.md) | Original concept and hackathon plan (input to everything below) |
| [PRD.md](PRD.md) | Goals, users, journeys, functional and non-functional requirements, scope, risks |
| [TECH_STACK.md](TECH_STACK.md) | Technologies, rationale, licensing decisions, configuration |
| [ARCHITECTURE.md](ARCHITECTURE.md) | Components, pipeline, state machines, jobs, storage, frontend, security |
| [DATA_CONTRACTS.md](DATA_CONTRACTS.md) | Schemas, enums, invariants |
| [API.md](API.md) | REST endpoints, errors, polling |
| [AGENTS.md](AGENTS.md) | Runtime agents, orchestrator, LLM guardrails, priority policy |
| [SAFETY_AND_PRIVACY.md](SAFETY_AND_PRIVACY.md) | Prohibited capabilities, language rules, data handling |
| [TESTING_STRATEGY.md](TESTING_STRATEGY.md) | Test levels, property tests, scenario tests |
| [DEMO_SCENARIOS.md](DEMO_SCENARIOS.md) | Demo footage, configuration, expected outcomes, walkthrough |
| [ROADMAP.md](ROADMAP.md) | Phases, milestones, cut list |
| [IMPLEMENTATION_PLAN_BACKEND.md](IMPLEMENTATION_PLAN_BACKEND.md) | Plan A (backend owner): ownership map, push rules, milestones, tasks B1 to B15 |
| [IMPLEMENTATION_PLAN_FRONTEND.md](IMPLEMENTATION_PLAN_FRONTEND.md) | Plan B (frontend owner): ownership map, push rules, milestones, tasks F1 to F12 |

## `.kiro` folder

| Path | Contents |
| --- | --- |
| `.kiro/steering/` | `product.md`, `architecture.md`, `coding-standards.md`, `ai-safety.md` (always included); `event-contracts.md` (included when editing contracts) |
| `.kiro/specs/mmss-backend/` | `requirements.md`, `design.md`, `tasks.md` for Plan A |
| `.kiro/specs/mmss-frontend/` | `requirements.md`, `design.md`, `tasks.md` for Plan B |
| `.kiro/hooks/` | `backend-tests.json`, `contract-sync.json`, `frontend-checks.json`, `safety-language-check.json` (all run on file save) |

## Decisions made while writing these documents

| ID | Decision | Reason |
| --- | --- | --- |
| D-1 | Use RF-DETR + supervision + ByteTrack (`trackers`) instead of Ultralytics YOLO. | Ultralytics YOLO is AGPL-3.0; the repo is MIT. See [TECH_STACK.md](TECH_STACK.md) section 6. |
| D-2 | LLM access through a provider-agnostic adapter, defaulting to an OpenAI-compatible API, plus a stub. | Works with hosted and local models; keeps tests and the demo offline-capable. |
| D-3 | Each agent has a deterministic core; the LLM only writes validated narrative text. Priority is policy-based. | Repeatability, no invented evidence, demo works with the LLM off. |
| D-4 | Vision Analysis Agent is deterministic (data quality checks) in the MVP. | Blueprint requires the vision pipeline to work without an LLM. |
| D-5 | Agents run in sequence: Vision, Behavior, Risk, Investigator. | Risk depends on Behavior and Vision outputs; the blueprint diagram showed them in parallel. |
| D-6 | Added an `AnalysisRun` entity with a frozen config snapshot. | Needed to re-run the same video with different settings and keep results comparable. |
| D-7 | Background work in a separate worker using a Postgres job table; frontend polls. | Keeps API responsive without adding Redis or WebSockets. |
| D-8 | Video timestamps are the only time axis; wall-clock display is optional and labeled simulated. | Blueprint examples mixed `21:43:12` and `00:12`. |
| D-9 | Pause and resume of a run is a stretch goal; MVP has start, cancel, and re-run. | Pausing a background job adds state handling with little demo value. |
| D-10 | Only structured text goes to the LLM; no frames. | Privacy and cost. |

## Blueprint issues to resolve outside these docs

- The blueprint's repository tree uses `sentinel-vision/` as the root and spec name. These documents use `MMSS` and `.kiro/specs/mmss/`.
- The blueprint proposes `docs/`; the repo already uses `documentation/`. These documents keep `documentation/`.
- Hook files are listed as `*.kiro.hook`. The hooks were created as JSON files in `.kiro/hooks/` (see the `.kiro` folder table above).
- `.kiro/agents/*.md` for custom development agents: confirm the format your Kiro version supports before relying on it in the write-up.
- The root `README.md` still says "A system of sorts" and should be replaced with a project overview, setup steps, and limitations before submission.