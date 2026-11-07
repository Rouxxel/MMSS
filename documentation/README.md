# MMSS Documentation

## Folder layout

```text
documentation/
  product/     what we are building and why
  technical/   how it is built
  quality/     safety, privacy, and testing
  plans/       who builds what, and when
```

The runtime agents spec lives at the repo root in [AGENTS.md](../AGENTS.md).

### product/

| Document | Contents |
| --- | --- |
| [mmss_project_blueprint.md](product/mmss_project_blueprint.md) | Original concept and hackathon plan (input to everything else) |
| [PRD.md](product/PRD.md) | Goals, users, journeys, functional and non-functional requirements, scope, risks |
| [ROADMAP.md](product/ROADMAP.md) | Phases, milestones, cut list |
| [DEMO_SCENARIOS.md](product/DEMO_SCENARIOS.md) | Demo footage, configuration, expected outcomes, walkthrough |

### technical/

| Document | Contents |
| --- | --- |
| [ARCHITECTURE.md](technical/ARCHITECTURE.md) | Components, pipeline, state machines, jobs, storage, frontend, security |
| [TECH_STACK.md](technical/TECH_STACK.md) | Technologies, rationale, licensing decisions, configuration |
| [DATA_CONTRACTS.md](technical/DATA_CONTRACTS.md) | Schemas, enums, invariants |
| [API.md](technical/API.md) | REST endpoints, errors, polling |
| [AGENTS.md](../AGENTS.md) (repo root) | Runtime agents, orchestrator, LLM guardrails, priority policy |

### quality/

| Document | Contents |
| --- | --- |
| [SAFETY_AND_PRIVACY.md](quality/SAFETY_AND_PRIVACY.md) | Prohibited capabilities, language rules, data handling |
| [TESTING_STRATEGY.md](quality/TESTING_STRATEGY.md) | Test levels, property tests, scenario tests |

### plans/

| Document | Contents |
| --- | --- |
| [IMPLEMENTATION_PLAN_BACKEND.md](plans/IMPLEMENTATION_PLAN_BACKEND.md) | Plan A (backend owner): ownership map, push rules, milestones, tasks B1 to B15 |
| [IMPLEMENTATION_PLAN_FRONTEND.md](plans/IMPLEMENTATION_PLAN_FRONTEND.md) | Plan B (frontend owner): ownership map, push rules, milestones, tasks F1 to F12 |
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
| D-1 | Use RF-DETR + supervision + ByteTrack (`trackers`) instead of Ultralytics YOLO. | Ultralytics YOLO is AGPL-3.0; the repo is MIT. See [TECH_STACK.md](technical/TECH_STACK.md) section 6. |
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