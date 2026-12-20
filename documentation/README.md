# MMSS Documentation

## Folder layout

```text
documentation/
  product/     what we are building and why
  technical/   how it is built
  quality/     safety, privacy, and testing
  plans/       who builds what, and when
```

The runtime agents spec lives in [RUNTIME_AGENTS.md](technical/RUNTIME_AGENTS.md).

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
| [DETECTION_PIPELINE.md](technical/DETECTION_PIPELINE.md) | How objects are detected: the cascade, detector bank, classes, verification, policy, alerts, training plan |
| [LIVE_SOURCES.md](technical/LIVE_SOURCES.md) | Live cameras: authorization, credentials, ingestion, retention, access gate, testing without a camera |
| [RUNTIME_AGENTS.md](technical/RUNTIME_AGENTS.md) | Runtime agents, orchestrator, LLM guardrails, priority policy |

### quality/

| Document | Contents |
| --- | --- |
| [SAFETY_AND_PRIVACY.md](quality/SAFETY_AND_PRIVACY.md) | Prohibited capabilities, language rules, data handling |
| [PRIVACY_REDACTION.md](quality/PRIVACY_REDACTION.md) | Face and license plate blurring: design, fail-closed rules, evaluation |
| [TESTING_STRATEGY.md](quality/TESTING_STRATEGY.md) | Test levels, property tests, scenario tests |

### plans/

| Document | Contents |
| --- | --- |
| [IMPLEMENTATION_PLAN_BACKEND.md](plans/IMPLEMENTATION_PLAN_BACKEND.md) | Plan A (backend owner): ownership map, push rules, milestones, tasks B1 to B15 |
| [IMPLEMENTATION_PLAN_FRONTEND.md](plans/IMPLEMENTATION_PLAN_FRONTEND.md) | Plan B (frontend owner): ownership map, push rules, milestones, tasks F1 to F12 |
## `.kiro` folder

| Path | Contents |
| --- | --- |
| `.kiro/steering/` | `product.md`, `architecture.md`, `coding-standards.md`, `ai-safety.md`, `learnings.md` (always included); `event-contracts.md` (included when editing contracts) |
| `.kiro/specs/mmss-backend/` | `requirements.md`, `design.md`, `tasks.md` for Plan A |
| `.kiro/specs/mmss-frontend/` | `requirements.md`, `design.md`, `tasks.md` for Plan B |
| `.kiro/hooks/` | `backend-tests.json`, `contract-sync.json`, `frontend-checks.json`, `safety-language-check.json`, `redaction-guard.json` (all run on file save) |
| `.kiro/skills/` | 20 on-demand skills. Backend: `mmss-fastapi`, `mmss-pydantic-contracts`, `mmss-database-jobs`, `mmss-video-pipeline`, `mmss-detection-tracking`, `mmss-specialist-detection`, `mmss-redaction-privacy`, `mmss-live-sources-alerts`, `mmss-zones-events`, `mmss-llm-agents`, `mmss-backend-testing`, `mmss-docker-compose`. Frontend: `mmss-nextjs-app`, `mmss-api-client`, `mmss-video-overlay`, `mmss-ui-design`, `mmss-live-alerts-ui`, `mmss-frontend-testing`. Cross-cutting: `mmss-safety-review`, `mmss-team-workflow` (single-owner branch, pull request, and CI workflow). |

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
| D-11 | Live cameras are in scope, in a late phase, for cameras the operator owns or is authorized to use. No discovery, no scanning, no public camera lists. | A camera reachable from the internet is not a camera you may use. Live adds secrets, retention, and an access gate, so it comes last. |
| D-12 | Faces and license plates are blurred in memory before anything is stored, shown, or sent. Redaction is fail-closed and cannot be turned off. | Privacy by default. Makes live use and model egress defensible. |
| D-13 | Detection is done by local trained detectors on every sampled frame (a "detector bank"). Language models never see every frame. | Cost, latency, privacy, repeatability. YOLO is one detector family; see D-17. |
| D-14 | Escalation ladder: detect, confirm over k of m frames, rules, second-opinion detector, optional vision-language check on blurred crops, alert, human review. | Fewer false alarms and an honest account of uncertainty. |
| D-15 | Alerts go to the operator (in-app, optional own webhook) only. No emergency calls, sirens, or locks. A model's verdict feeds a fixed policy table and cannot dismiss or create incidents. | A model can be wrong. A person decides. |
| D-16 | Weapons, fire, smoke, and hazard labels are reported as candidates about objects, with wording rules and new prohibited terms. | Avoids labeling people and avoids false certainty. |
| D-17 | Open decision OD-1: RF-DETR (repository stays MIT) or Ultralytics YOLO (repository becomes AGPL-3.0). Default is RF-DETR until decided. | Licensing. Decide before Phase 5. |
| D-18 | Plans are phased with `[ ]` subtasks. Spec `tasks.md` files hold phase-level checkboxes only. | One place to tick subtasks, no drift. |
| D-19 | The `general` detector reads the raw frame once, in memory, and shares its boxes with the redactor. Everything that stores, serves, or sends pixels uses the redacted frame. | Avoids running the same model twice. Boxes are not pixels. |

## Blueprint issues to resolve outside these docs

- The blueprint's repository tree uses `sentinel-vision/` as the root and spec name. These documents use `MMSS` and `.kiro/specs/mmss/`.
- The blueprint proposes `docs/`; the repo already uses `documentation/`. These documents keep `documentation/`.
- Hook files are listed as `*.kiro.hook`. The hooks were created as JSON files in `.kiro/hooks/` (see the `.kiro` folder table above).
- `.kiro/agents/*.md` for custom development agents: confirm the format your Kiro version supports before relying on it in the write-up.

## Open spec gaps

Small inconsistencies or untested assumptions. Each has an owner subtask. Resolve with a failing test first, then update the affected document in the same commit. Tick the box when closed.

| ID | Gap | Subtask | Where described | Closed |
| --- | --- | --- | --- | --- |
| G-1 | Event `sequence` order versus events confirmed late with earlier timestamps. Proposed fix: hold-back buffer with a watermark. | B3.9 | ARCHITECTURE section 5.4, `mmss-zones-events` | [x] Closed by B3.9 (event emitter with the hold-back watermark). |
| G-2 | A dwell threshold crossed while the zone state is `ExitingPending`. | B3.8 | ARCHITECTURE section 5.2, `mmss-zones-events` | [x] Closed by B3.8 (zone state machine, failing test first). |
| G-3 | Whether Next.js `rewrites()` truncate large request bodies. Test 100 MB+ uploads and Range seeking. May need CORS on the API. | M4-03 (GitHub #30) | `mmss-nextjs-app` | [ ] |
| G-4 | Template `DOCKERFILE` health check path, missing migrations, and `0.0.0.0` default host. | B0.4, B0.5 | `mmss-docker-compose` | [x] Closed by B0.4 (health at `/api/health`, `HOST` defaults to `127.0.0.1`) and B0.5 (DOCKERFILE health check, `alembic upgrade head` before start). |
| G-5 | `secure_file_io` has no streaming writer. | B1.3 | `mmss-fastapi` | [x] Closed by B1.3 (confined `stream_to_file` helper in `resources/storage`). |
| G-6 | Detector family (RF-DETR with MIT, or Ultralytics YOLO with AGPL-3.0). | B5.0 | TECH_STACK section 6.5 | [x] Closed by B5.0 (decision OD-1: option A, RF-DETR; the repository stays MIT). |
| G-7 | No confirmed permissive pretrained models for plates, weapons, fire, smoke, or hazard labels. Training and dataset licenses are required. | Milestone 8 (M8-01 to M8-07) | DETECTION_PIPELINE section 3 | [ ] |
| G-8 | Who owns the model track (`ml/`). | Milestone 8 owner (the single maintainer) | PRD OQ-7 | [ ] |
| G-9 | Real RTSP behavior depends on the OpenCV build and the camera. Verify FFmpeg option strings and reconnect behavior. | B7.4 done against the RTSP simulator; a real-camera check (B7.13, optional) is still open | LIVE_SOURCES section 4 | [ ] |
