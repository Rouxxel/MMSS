# MMSS Implementation Plan A: Backend

> **Historical document.** The Kiroween hackathon ended on 2026-12-04. Remaining work is tracked in the project task backlog (GitHub issues #1-#78) per [documentation/specs/PRD.md](../specs/PRD.md). This file is kept for history.

| Field | Value |
| --- | --- |
| Owner | Sebastian (backend) |
| Document version | 0.2 |
| Last updated | 2026-11-07 |
| Kiro spec | `.kiro/specs/mmss-backend/` (phase-level tasks) |
| Partner plan | [IMPLEMENTATION_PLAN_FRONTEND.md](IMPLEMENTATION_PLAN_FRONTEND.md) |
| Related | [ROADMAP.md](../product/ROADMAP.md), [PRD.md](../product/PRD.md), [ARCHITECTURE.md](../technical/ARCHITECTURE.md), [DETECTION_PIPELINE.md](../technical/DETECTION_PIPELINE.md), [LIVE_SOURCES.md](../technical/LIVE_SOURCES.md), [PRIVACY_REDACTION.md](../quality/PRIVACY_REDACTION.md), [API.md](../technical/API.md), [DATA_CONTRACTS.md](../technical/DATA_CONTRACTS.md), [RUNTIME_AGENTS.md](../technical/RUNTIME_AGENTS.md), [TESTING_STRATEGY.md](../quality/TESTING_STRATEGY.md) |

This plan covers everything under `backend/`, the shared infrastructure files, and the backend half of the Kiro setup. It starts from the existing FastAPI template in `backend/`.

## How to use this checklist

- Every subtask has a box. Change `[ ]` to `[x]` in the same commit as the work.
- A phase is done only when all its boxes are ticked and its demo works. Then tick the phase box in the progress table and in `.kiro/specs/mmss-backend/tasks.md`.
- Subtask IDs are `B<phase>.<n>`. Use them in commit messages: `B2.8: pixelate redacted regions`.
- Read the listed skill before starting a subtask group. Skills are in `.kiro/skills/`.
- If a subtask needs a decision, it says so. Do not guess; ask in chat.

## Progress

| Phase | Name | Dates | Done |
| --- | --- | --- | --- |
| 0 | Foundation and contract | Nov 7 to 9 | [x] |
| 1 | Sessions, video, zones | Nov 10 to 13 | [x] |
| 2 | Jobs, sampling, redaction | Nov 12 to 16 | [x] |
| 3 | Detection, events, incidents | Nov 15 to 20 | [x] |
| 4 | Agents, reports, review | Nov 19 to 23 | [ ] |
| 5 | Specialist detection | Nov 24 to 28 | [ ] |
| 6 | Verification and alerts | Nov 26 to 30 | [x] |
| 7 | Live sources | Nov 28 to Dec 1 | [x] |
| 8 | Hardening and delivery | Nov 30 to Dec 2 | [ ] |
| 9 | Stretch (only if ahead) | n/a | [ ] |

Gates: **G1** Nov 23 core demo runs 10 times in a row. **G2** Nov 29 go/no-go per specialist class and for live. **G3** Nov 30 feature freeze. See the roadmap.

## Ownership map

Both people push directly to `main`. File ownership replaces pull-request review. Never edit a file you do not own; ask the owner.

| Path | Owner | The other person |
| --- | --- | --- |
| `backend/**`, `config/detector_bank.json` | Backend | Never edits |
| `contracts/openapi.json` (generated) | Backend | Reads only |
| `scenarios/*.json`, `sample-videos/README.md` | Backend | Reads only |
| Root `docker-compose.yml`, root `.gitignore`, `backend/.env.example` | Backend | Asks for changes |
| `.kiro/steering/*`, `.kiro/specs/mmss-backend/`, backend hooks, backend skills | Backend | Proposes edits in chat |
| `documentation/technical/*`, `documentation/quality/*`, `documentation/technical/RUNTIME_AGENTS.md` | Backend | Sends notes |
| `ml/**` (datasets manifest, training, evaluation, model cards) | Model track owner. Suggested: Frontend, to be confirmed (PRD OQ-7). Until confirmed: Backend. | |
| `frontend/**`, `.kiro/specs/mmss-frontend/`, frontend hooks, frontend skills | Frontend | Never edits |
| Root `README.md`, `documentation/KIRO_WRITEUP.md`, `documentation/product/*` | Frontend | Sends notes |
| `.kiro/hooks/safety-language-check.json`, `.kiro/hooks/redaction-guard.json`, `mmss-safety-review`, `mmss-team-workflow` | Shared | Tell the other person before editing |
| Demo footage | Both | Recorded together |

## Push rules

1. Run `git pull --rebase` before every push.
2. Keep commits small: one subtask each.
3. Never commit `.env`, secrets, model weights, or videos (unless the license allows).
4. After the M0 contract freeze (Nov 9), contract changes are additive only.
5. A breaking contract change requires telling the partner first and regenerating `contracts/openapi.json` in the same commit.

## Dependencies on the frontend plan

| Backend subtask | Unblocks frontend |
| --- | --- |
| B0.19 contract freeze | F1.1 (generated types) |
| B1.1, B1.2 sessions, stats | F1.7 |
| B1.4, B1.5 upload, streaming | F2.2, F2.4 |
| B1.6 zones | F2.6 |
| B2.5 runs and status | F2.7, F3.1 |
| B3.7 detections | F3.4 |
| B3.9 events | F3.2 |
| B3.10 incidents | F3.5, F4.1 |
| B4.6 incident detail and report | F4.2 |
| B4.7 reviews | F4.5 |
| B5.8 candidate rules, B3.3 `/api/detectors` | F5.x |
| B6.7 alerts | F6.2, F6.3 |
| B7.3, B7.7, B7.10 sources, live, auth | F7.x |

## Resources to provide

| Resource | Needed by | Notes |
| --- | --- | --- |
| Decision OD-1: detector family (RF-DETR with MIT, or Ultralytics YOLO with AGPL-3.0) | B5.0 | See TECH_STACK section 6.5 |
| GPU access for training (free notebook GPU or rented) | M.4 to M.7 | CPU training is not practical |
| Datasets with usable licenses | M.2 | Audit each one |
| Demo footage and inert props | B3.12, B8.1 | Recorded together |
| Demo laptop specs | B3.4 | CPU and RAM for the benchmark |
| Text LLM provider, base URL, model | B4.8 | Must support JSON schema or JSON mode |
| Optional multimodal model (hosted or local) | B6.3 | Off by default |
| A team-owned camera, or the RTSP simulator | B7.13 | |
| Zone coordinates for `warehouse-demo.json` | B1.8 | From the recorded footage |

## Skills by phase

| Phase | Skills |
| --- | --- |
| 0 | `mmss-team-workflow`, `mmss-docker-compose`, `mmss-fastapi`, `mmss-pydantic-contracts`, `mmss-backend-testing` |
| 1 | `mmss-fastapi`, `mmss-database-jobs`, `mmss-video-pipeline`, `mmss-zones-events`, `mmss-pydantic-contracts` |
| 2 | `mmss-database-jobs`, `mmss-video-pipeline`, `mmss-redaction-privacy`, `mmss-docker-compose` |
| 3 | `mmss-detection-tracking`, `mmss-zones-events`, `mmss-video-pipeline`, `mmss-backend-testing` |
| 4 | `mmss-llm-agents`, `mmss-fastapi`, `mmss-backend-testing`, `mmss-safety-review` |
| 5 | `mmss-specialist-detection`, `mmss-detection-tracking`, `mmss-zones-events`, `mmss-safety-review` |
| 6 | `mmss-llm-agents`, `mmss-redaction-privacy`, `mmss-live-sources-alerts`, `mmss-safety-review` |
| 7 | `mmss-live-sources-alerts`, `mmss-video-pipeline`, `mmss-docker-compose`, `mmss-redaction-privacy` |
| 8 | `mmss-backend-testing`, `mmss-safety-review`, `mmss-docker-compose` |

---

## Phase 0: Foundation and contract (Nov 7 to 9)

Goal: the repo is clean, the stack starts, and every endpoint exists with its final shape so the frontend can work.

### Repository and Kiro

- [ ] B0.1 Pull `main`. Read `.kiro/steering/`, your spec, and the skills. Open the Agent Hooks panel and confirm the hooks load.
- [x] B0.2 Remove `test_*.py` and `*_test.py` from `backend/.gitignore`.
- [x] B0.3 Delete the example routers, `example_item_service.py`, and `models_example.py`. Remove Redis (`root_endpoint.py`, `main.py`, `src/resources/cache/`, requirements).
- [x] B0.4 Move health to `/api/health`. Add a `HOST` env override that defaults to `127.0.0.1`.
- [x] B0.5 Update `backend/DOCKERFILE`: health check at `/api/health`, run `alembic upgrade head` before the API starts, create `/data` owned by `appuser`.
- [x] B0.6 Write root `docker-compose.yml` (`db`, `api`, ports on `127.0.0.1`, volumes `mmss-db` and `mmss-data`; `worker` and `web` commented until ready) and `backend/.env.example` with every variable in TECH_STACK section 5.2 (the backend owns its environment file; there is no root `.env.example`).
- [x] B0.7 Create `requirements.txt` (pinned) and `requirements-dev.txt`. Add `pytest.ini` with markers `slow` and `llm`.
- [x] B0.8 Test: `/api/health` returns 200 with `status: ok`.

### Core infrastructure

- [x] B0.9 `settings.py` (env) and the `"mmss"` section in `config_file.json`. Add `src/utils/route_config.py` (`resource_cfg`, `route_cfg`, `limit_for`).
- [x] B0.10 SQLAlchemy engine and session. Alembic setup. Migration 0001 for `sessions`. Migrations run on `api` start.
- [x] B0.11 `ids.py` (prefixed ULIDs including `src`, `ver`, `alr`). Test prefixes and ordering.
- [x] B0.12 `problem_details.py`: `MmssError` and handlers for `MmssError`, `HTTPException`, validation, 429, catch-all. Tests for each.
- [x] B0.13 Rate limits in `config_file.json`: polling 600/m, upload 10/m, login 10/m, others 120/m.
- [x] B0.14 `tests/conftest.py`: temp `DATA_DIR` with `set_allowed_root`, test database, `TestClient`.

### Contract skeleton

- [x] B0.15 `MmssModel` base, all enums (including `ObjectGroup`, new `EventType`, `RuleId`, `VerificationVerdict`, `AlertLevel`, `SourceKind`), and the class registry in `src/models/`.
- [x] B0.16 All entity models from DATA_CONTRACTS sections 3 and 5 (Session, Video, Zone, Run, Detection, Track, Event, Incident, AgentFinding, Report, Review, Source, Verification, Alert).
- [x] B0.17 One router file per resource with typed `response_model`, returning fixtures: sessions, video, zones, scenarios, runs, detections, events, incidents, reviews, reports, frames, detectors, sources, live, alerts, auth, stats, system, health.
- [x] B0.18 `tests/fixtures/contract_examples.py`: warehouse demo incident, a candidate incident with a verification, an alert, a source.
- [x] B0.19 `scripts/export_openapi.py` writes `contracts/openapi.json` (sorted keys). Snapshot test. Round-trip tests (P-12). `extra="forbid"` tests.
- [ ] B0.20 Tell the partner the contract is frozen as v1.0 (**M0**).

**Phase 0 demo:** `docker compose up db api` serves `/api/docs` listing every endpoint. The partner can run `npm run gen:api`.

---

## Phase 1: Sessions, video, zones (Nov 10 to 13)

Goal: a user can create a session, upload an MP4, play it, and save a zone.

- [x] B1.1 Sessions service: create, list (cursor pagination), get, delete with cascade and storage removal (`set_allowed_root(DATA_DIR)`). Tests.
- [x] B1.2 `/api/stats` and `/api/system` (no secrets, includes `live_enabled`, `vlm_enabled`, redaction info, detector list placeholder).
- [x] B1.3 Confined `stream_to_file` helper in `resources/storage`. Test path escape attempts.
- [x] B1.4 Upload: reject early by `Content-Length`, chunked copy with a size cap, extension and MIME check, OpenCV probe, duration limit, timestamp-source detection, `videos` migration. Tests for 413, 415, 422, 409.
- [x] B1.5 Range streaming for the video. Verify Starlette's `FileResponse` first. Tests for 206 and 416.
- [x] B1.6 Zones: `zones/geometry.py` (build polygon, anchor, covers), `PUT` and `GET /zones`, `zone-invalid`, session becomes `ready`, `zones` migration. Zone rules include a `groups` list (default `["person"]`).
- [x] B1.7 Tests: geometry units, P-8, P-9.
- [x] B1.8 `scenarios/warehouse-demo.json` and `GET /api/scenarios`.
- [x] B1.9 Session `source_type` and `source_id` fields exist (live not enabled yet).

**Phase 1 demo:** create a session, upload the demo clip, play it from `/api/sessions/{id}/video`, apply the preset, read it back.

---

## Phase 2: Jobs, sampling, redaction (Nov 12 to 16)

Goal: a run walks through sampled frames, and every stored frame is blurred. Redaction ships before any detector.

### Jobs and sampling

- [x] B2.1 Migrations for `jobs`, `analysis_runs`, `frames`.
- [x] B2.2 `jobs/`: enqueue, claim with `FOR UPDATE SKIP LOCKED`, heartbeat thread, stale sweep, cancel flag. Tests including two competing sessions.
- [x] B2.3 `worker.py` with one loop per job type (`analyze_run` now; `verify_incident`, `investigate_incident`, `live_run` stubs). Starts from `backend/`.
- [x] B2.4 `VideoSource` protocol, `FileVideoSource`, `SyntheticVideoSource`, sampler (grab and retrieve). P-1.
- [x] B2.5 `POST /analyze` (409 `run-active`, `session-not-ready`, 422 `detector-unavailable`), `POST /runs/{id}/cancel`, `/status`, `/runs`. The run stores the full v0.2 config snapshot.
- [x] B2.6 Add the `worker` service to Compose (waits for `api` to be healthy).

### Redaction

- [x] B2.7 `redaction/`: `RedactedFrame` type (only `Redactor.apply()` constructs it), `Redactor`, `FakeRedactor`. **Read `mmss-redaction-privacy` first.**
- [x] B2.8 Pixelation with padding, minimum cell size, clipping. Test: inside changes, outside unchanged, output shape equals input shape (P-15).
- [x] B2.9 Face adapter with YuNet through `cv2.FaceDetectorYN`. `scripts/download_weights.py` fetches the ONNX file and checks its SHA-256. Discard landmarks.
- [x] B2.10 Hold frames (`REDACTION_HOLD_FRAMES`) and minimum face size. Test with a scripted miss.
- [x] B2.11 Plate fallback: blur the lower band of vehicle boxes. Vehicle boxes come from an injected `VehicleLocator` (fake in tests). The real binding comes in B3.6.
- [x] B2.12 Fail-closed: a redaction exception drops the frame and counts `frames_failed` with reason `redaction`. More than 5% fails the run. Missing face model gives `redaction-unavailable` at run start.
- [x] B2.13 Run `redaction_stats` (counts only). Include in `/status` and the run record.
- [x] B2.14 Frame store, evidence writer, and crop writer accept `RedactedFrame` only (type-checked at runtime). `GET /api/runs/{id}/frames/{n}` and `GET /preview-frame` serve redacted images.
- [x] B2.15 Leak test: after a scripted run, every JPEG on disk and every image response passes a check that scripted face regions are blurred (INV-13, INV-14).
- [x] B2.16 `redaction-guard` hook: confirm it loads and reports on a deliberate violation.
- [x] B2.17 Benchmark redaction cost per frame. Record it (NFR-13, 25% budget).

**Phase 2 demo:** start a run on the demo clip with a synthetic detector. Progress moves, saved frames show blurred faces (use consented footage), cancel works.

---

## Phase 3: Detection, events, incidents (Nov 15 to 20)

Goal: person detection and zone incidents work end to end. The zone demo reaches an open incident.

### Models and detector bank

- [x] B3.1 Add pinned `rfdetr`, CPU `torch` and `torchvision` (extra index), `supervision`, `trackers`. Build step downloads weights. Create `backend/MODEL_LICENSES.md`. Check `torch.cuda.is_available()` is false in the image.
- [x] B3.2 `Detector` protocol, class registry binding, `RFDetrAdapter` for `general` (person, animal, vehicle, COCO knife and bat as low-trust). Filter by registry. Scale boxes back. Multi-group `FakeDetector`.
- [x] B3.3 Detector bank: `config/detector_bank.json` loader, schedules, class-wise NMS merge, availability flags. `GET /api/detectors`.
- [x] B3.4 **Spike.** `scripts/benchmark_detector.py`: Nano and Small at widths 640 and 960, with and without redaction, inside Docker on the demo laptop. Write the table into TECH_STACK. Choose defaults for model, `INFERENCE_MAX_WIDTH`, and `DEFAULT_SAMPLING_FPS`. Check NFR-1 and NFR-13.
- [x] B3.5 Per-group trackers (`ByteTrackAdapter`, `PassthroughTracker`). New tracker per run. Tracker frame rate equals `sampling_fps`. Drop pending IDs.
- [x] B3.6 Pipeline wiring: `general` runs on the raw frame in memory, its vehicle boxes feed the redactor, the other adapters run on the `RedactedFrame`. Persist detections and track statistics (migrations `detections`, `tracks`).
- [x] B3.7 `GET /detections` windows (60 s max, empty frames included). Annotated frames drawn from the redacted frame and cached.

### Events and incidents

- [x] B3.8 Zone state machine and track lifecycle (pure). **Resolve spec gap G-2** (dwell crossed during exit-pending) with a failing test first; update ARCHITECTURE section 5.2 if needed.
- [x] B3.9 Event emitter with the hold-back watermark. **Resolve spec gap G-1** with a failing test first. `events` migration. `GET /events?after_sequence=` with filters (including `object_group`).
- [x] B3.10 Incident rules for `restricted_entry` and `prolonged_presence`, dedup constraint, upgrade, close, cancel and video-end handling. `incidents` migration. Session incidents, `/api/incidents`, and detail endpoints.
- [x] B3.11 `incidents/policy.py` with `priority_for` (P-1 to P-3 now, the rest in B5.9).
- [x] B3.12 Tests: P-2 to P-7, INV-7, P-5. Scenarios S-1, S-2, S-3, S-3b, S-3c, S-4, S-5, S-7, S-8, S-23.
- [x] B3.13 Import-boundary test for the pure packages.

**Phase 3 demo:** the demo clip produces tracked person boxes, entry, dwell and exit events at the expected times, and one open incident. Stored frames are blurred.

---

## Phase 4: Agents, reports, review (Nov 19 to 23)

Goal: gate G1. The complete zone demo works with and without the text LLM.

- [x] B4.1 Orchestrator, context builders, step failure rules, one transaction per step. Test that no context holds bytes or paths (PROH-8).
- [x] B4.2 Vision Analysis agent (deterministic) with all signals.
- [x] B4.3 Behavior Analysis agent (deterministic core and templates).
- [x] B4.4 Safety and Risk agent using `priority_for`. Templates.
- [x] B4.5 Incident Investigator: timeline, evidence selection, report builder, Markdown renderer. Migrations `agent_findings`, `reports`, `incident_events`.
- [x] B4.6 `GET /incidents/{id}` (events, findings, reviews, `report_available`) and `GET /report?format=json|markdown`.
- [x] B4.7 Reviews: migration (append-only), `POST /review`, transitions, 409 and 422 rules. Reviews appear in the report.
- [x] B4.8 LLM layer: `LLMClient`, OpenAI-compatible client, `StubClient`, `prohibited_terms.py` (v0.2 list), grounding validator, prompts v1, retry and fallback. Properties P-10 and P-11.
- [x] B4.9 Enable the text LLM in Behavior, Risk, and Investigator. Pick the default model (PRD OQ-5). Manual evaluation of 10 incidents (`llm` marker). Done: Nebius AI Studio, text LLM `nvidia/nemotron-3-super-120b-a12b`, VLM `nvidia/Nemotron-3.5-Super-VL`. 26 of 30 steps accepted on the 10 synthetic incidents; see TECH_STACK.md section 3.7 and BACKEND_REMAINING_WORK.md.
- [x] B4.10 Tests: priority boundaries, P-13, P-14, template snapshots, agent-failure integration, scenario S-6, determinism (INV-11).
- [x] B4.11 **G1:** run the full zone demo 10 times in a row with identical events, incidents, and priorities. Write the result in chat.

**Phase 4 demo:** the demo incident reaches `awaiting_human_review`, priority medium, with blurred evidence frames and a report.

---

## Phase 5: Specialist detection (Nov 24 to 28)

Goal: animals, weapon-like candidates, fire, smoke, and hazard labels with host objects, each enabled only with measured metrics. Pure logic is tested with scripted detections first, so this phase does not wait for weights.

- [x] B5.0 **Decision OD-1:** confirm RF-DETR (MIT) or Ultralytics YOLO (AGPL-3.0). If YOLO, change `LICENSE` and the adapter before continuing.
- [x] B5.1 Finish the class registry and validators. Faces and plates cannot be created as detections.
- [x] B5.2 `perception/confirmation.py`: k-of-m confirmation and clear logic (pure). Candidate events `candidate_detected` and `candidate_cleared`. P-16.
- [x] B5.3 Animal group from `general`. Zones can list `animal`. Rule `animal_presence`. Scenario S-11.
- [x] B5.4 `weapons` adapter. Reports availability from installed weights. Person-gated crop mode (crop, upscale, detect).
- [x] B5.5 `hazards` adapter (fire, smoke), every 2nd sampled frame.
- [x] B5.6 `signs` adapter (hazard labels and host objects), about every 5 seconds, static-group deduplication by overlap.
- [x] B5.7 `perception/association.py`: hazard label to host (at least 60% inside, highest share wins) and weapon-like overlap with a person track. P-17. Scenarios S-17 and S-18.
- [x] B5.8 Incident rules `weapon_candidate`, `fire_or_smoke`, `hazard_label`, `animal_presence`. Generalize the dedup key. Fixed title templates.
- [x] B5.9 Full `policy-v2` (P-1 to P-11). Risk agent update. Vision agent candidate signals. Behavior and Investigator candidate patterns and evidence rules. P-18.
- [x] B5.10 Wording tests: titles, templates, and prompts contain no prohibited term. Run the `mmss-safety-review` checklist.
- [x] B5.11 Scripted scenarios S-12 to S-18 with `FakeDetector` (no verification yet). Done for S-13, S-16, S-17, S-18 and the weapon-like candidate near a person; S-12, S-14 and S-15 need the verification of Phase 6.
- [ ] B5.12 For each real adapter: obtain weights from the model track, run `ml/eval`, record precision, recall, and false alarms per hour. Enable an adapter in `detector_bank.json` only with metrics. Others stay unavailable.
- [ ] B5.13 Re-benchmark with all enabled adapters. Tune schedules and sampling. Record the table.

**Phase 5 demo:** a scripted clip shows each group with its label, confidence, and host object. Real adapters appear as available or unavailable in `/api/detectors`.

---

## Phase 6: Verification and alerts (Nov 26 to 30)

Goal: a new candidate gets a second check and an alert within seconds. Nothing acts on third parties.

- [x] B6.1 Migrations `verifications` and `alerts`.
- [x] B6.2 `Verifier` protocol and `CropRedetectVerifier` (padded full-resolution crop, larger model). Crop writer takes `RedactedFrame` only.
- [x] B6.3 `VisionClient` protocol, OpenAI-compatible multimodal client, `StubVisionClient`. Rate limit and per-candidate cache. Test that non-`RedactedFrame` input is rejected (INV-17).
- [x] B6.4 Verification response validator (schema, length, prohibited and identity terms). Prompt `verify-v1.md`. Failure stores `unavailable`.
- [x] B6.5 Visual Verification agent and merge rules (disagreement gives `inconclusive`).
- [x] B6.6 `verify_incident` job on incident open: verification (candidate rules), provisional priority, alert step.
- [x] B6.7 Alert templates (pure), dispatcher, `alerts` endpoints (`GET /alerts`, `POST /alerts/{id}/ack`). Acknowledgment does not change the incident status.
- [x] B6.8 Optional webhook sender (default off) and a local receiver for tests. Exactly one POST with the template text.
- [x] B6.9 Incident detail returns `verifications` and `alerts`. Report includes the verification section.
- [x] B6.10 Scenarios S-12 to S-16 and S-22 with stubs. Properties P-18 to P-20. Check that a verdict cannot dismiss or create an incident (INV-19).
- [x] B6.11 Measure alert latency (NFR-15).
- [x] B6.12 Run the `mmss-safety-review` checklist on the new prompts, templates, and alert text.

**Phase 6 demo:** a scripted candidate opens an incident, an urgent or notice alert appears with "Automated check: ...", the operator acknowledges it, and no external request is made unless the webhook is configured.

---

## Phase 7: Live sources (Nov 28 to Dec 1)

Goal: analyze a stream from a camera the team owns, with blurred frames only, retention, and an access gate. Test with the simulator first.

- [x] B7.1 `LIVE_ENABLED` gate. Live endpoints return `live-disabled` unless `MMSS_ACCESS_TOKEN` and `MMSS_SECRET_KEY` are set.
- [x] B7.2 `sources/secrets.py` (Fernet). Test that the stored value is not the plain URL.
- [x] B7.3 `sources` migration. CRUD with the authorization confirmation (422 without). Masked URLs only in responses (INV-20). `source-in-use` on delete.
- [x] B7.4 `RtspVideoSource`: FFmpeg backend with TCP, reader thread keeping the latest frame, stale-frame skip, reconnect with backoff, health states. `FakeLiveSource`. P-19.
- [x] B7.5 `POST /sources/{id}/test` returns one redacted preview.
- [x] B7.6 `live_run` job: reuse the pipeline with the live sampler, pre-roll buffer in memory, `MAX_LIVE_SOURCES`, stop request, `mode = live` run.
- [x] B7.7 Live endpoints: start, stop, `GET /live/frame` (redacted, optional annotation, no-store), `GET /live/status`.
- [x] B7.8 On incident open, write pre-roll frames as redacted evidence. No continuous frame storage in live mode.
- [x] B7.9 Retention sweep (`RETENTION_DAYS`). Test that only old live data is deleted.
- [x] B7.10 Access gate: `/auth/login`, `/auth/logout`, `/auth/me`, HTTP-only cookie, dependency enforcing it when a token is set. Rate limit login.
- [x] B7.11 Compose dev profile `rtsp-sim` (MediaMTX with FFmpeg looping a clip). Document it.
- [x] B7.12 Scenarios S-20 and S-21 end to end with the simulator.
- [ ] B7.13 (Optional, G2) Test with a team-owned camera. Everyone in view has agreed. Not done: needs a real team-owned camera (gate G2).

**Phase 7 demo:** start a live run from the simulator, see blurred annotated frames, an event, and an alert, then stop. Stored data contains no raw frames.

---

## Phase 8: Hardening and delivery (Nov 30 to Dec 2)

- [x] B8.1 Real-footage scenario tests marked `slow` (timestamps within 1.0 s, counts and priorities exact). Done: `tests/integration/test_phase8_real_footage.py` (`slow`, needs `MMSS_TEST_CLIP`): two identical real runs, counts and priorities equal the golden file, timestamps within 1.0 s, and every face visible in the 1280 px output lies inside a blurred area.
- [ ] B8.2 Redaction evaluation report on the labeled set. Send the numbers to the frontend owner for the README. **Open.** `scripts/scan_stored_frames.py` and the guarded `slow` test exist, but no labeled face set does, so recall is unmeasured. Needs a labeled, consented or licensed set from the team. Findings and counts are in `PRIVACY_REDACTION.md` section 7.1.
- [x] B8.3 Demo clip passes 10 consecutive identical runs, offline, with `LLM_ENABLED=false` and `VLM_ENABLED=false`. Done for the crowd clip (the warehouse demo clip does not exist yet): 10 consecutive runs gave 193 events and 17 incidents each time with identical events, titles, priorities and times, all `awaiting_human_review` with complete findings and a report, `LLM_ENABLED=false`, `VLM_ENABLED=false`. `tests/integration/test_phase8_offline.py` proves a candidate runs end to end with no non-loopback connection. Not done: a run with the network physically unplugged.
- [x] B8.4 Structured JSON logs with `session_id`, `run_id`, and `incident_id`. No URLs with credentials, no payloads. Done: JSON lines with `session_id`, `run_id`, `incident_id` (API middleware and worker), credentials in URLs and `key=value` secrets scrubbed, `LOG_FORMAT=text` as an escape hatch. Test: `unit/test_logging.py`.
- [x] B8.5 Final performance table (per adapter, with redaction). Image size and build time notes. Done: `TECH_STACK.md` section 3.6.2. 0.318 s per sampled frame end to end, 600 frames about 191 s (NFR-1 met). Specialist adapters not measured (no weights). Cold image build time not measured; image size 4.58 GB.
- [x] B8.6 Update ARCHITECTURE, TECH_STACK, DATA_CONTRACTS, API, TESTING_STRATEGY to match the code. Write `sample-videos/README.md` and finish `MODEL_LICENSES.md`. Done for TECH_STACK, API, TESTING_STRATEGY, PRIVACY_REDACTION, `sample-videos/README.md` and `MODEL_LICENSES.md`. ARCHITECTURE and DATA_CONTRACTS were then re-read line by line against the code. That re-read found a bug, fixed: `queue.sweep_stale` failed the whole run for a stale incident job and left the incident in `analyzing`. A stale `investigate_incident` now sets the incident `analysis_incomplete` (and finalizes the run); a stale `verify_incident` no longer touches the run. The worker's exception path does the same for a raised investigation. Tests: `test_jobs.py`. Also reconciled: RUNTIME_AGENTS.md section 5.2 now says a failed Risk agent leaves the provisional priority in place (flagged `priority_provisional = true`), matching DATA_CONTRACTS section 3.8 and the code; zone-verification wording (display only) aligned in ARCHITECTURE, DATA_CONTRACTS 5.5 and INV-19, and DETECTION_PIPELINE. The crowd clip's source and license are unknown and flagged in `sample-videos/README.md`.
- [x] B8.7 Final dependency pins in both requirements files. Done: all runtime and dev pins are exact and match the installed versions; none of the forbidden packages are installed. Transitive dependencies are not locked.
- [x] B8.8 Pre-demo `mmss-safety-review` pass: search commands, read the demo report aloud, network-off check. Partly done: prohibited-term, dependency and identity searches over `backend/src` (only negations, prompts and comments hit), a demo report read for tone (one grammar fix), the offline test. Not done: the frontend searches, a real network-off run, and the frame-by-frame check of a recording (none exists yet).
- [ ] B8.9 Check that no unblurred face or plate exists in any stored file or recording. **Open.** Not established. The stored-frame scan re-detects pixelated blocks, so it cannot prove absence (see the script header). Stronger evidence: the `slow` unblurred-reference test passes on one clip. Uploaded originals are stored unblurred by design in file mode. A frame-by-frame check of the final recording is still required.

## Phase 9: Stretch (only after G1 and G2)

- [x] B9.1 Model-requested verification. **Done as option (b), not the original tool design:** zone incidents (`restricted_entry`, `prolonged_presence`) now get an automatic deterministic second-opinion check in `verify_incident` (`verification/service.py`, `_verify_zone_incident`). The second-opinion detector re-detects the tracked object in a 50% padded crop of the redacted entry frame. One `Verification` is stored (`method = crop_redetect`, `generation.method = deterministic`) for display and traceability. No VLM call, no Visual Verification finding, no status change. A failed check stores `unavailable` and the incident is not `analysis_incomplete`. **Policy-v2 is unchanged:** P-1 to P-3 still decide from rule and measured time; the orchestrator and Risk agent pass `unavailable` to `priority_for` for zone rules, and the alert text is unchanged. The verify adapter now also covers the `person` group. No `request_verification` tool was built (option c rejected). Tests: `integration/test_zone_verification.py`.
- [x] B9.2 Run comparison endpoint. Done: `GET /sessions/{id}/runs/compare` (pure logic in `investigation/compare.py`; tests `unit/test_phase9_compare_logic.py`, `integration/test_phase9_zones_and_compare.py`). Shows G4: raising the dwell threshold between two runs removes the incident, and the comparison lists the threshold as the only difference.
- [x] B9.3 Multiple zones. Done: up to 8 zones with different names (the event engine and incident rules already kept one state machine per track and zone); one incident per track and zone; identical results on a second run.

---

## Model track (`ml/`)

Starts Nov 12. Suggested owner: the frontend owner after frontend Phase 3 (PRD OQ-7). If not accepted, the backend owner takes it and the cut list applies earlier. Read `mmss-specialist-detection`.

- [x] M.1 Create `ml/` (datasets manifest template, train, eval, model_cards). Scaffold only: no datasets, weights, or metrics. Training script is a NotImplementedError skeleton.
- [ ] M.2 Find candidate datasets for plates, firearms, bladed objects, blunt objects, fire, smoke, hazard labels, and host objects. Record name, link, license, classes, size, and whether derived weights may be redistributed. Reject unclear terms.
- [ ] M.3 Map dataset classes to the class registry. Convert to COCO or YOLO format. Split train, validation, test.
- [ ] M.4 Set up a GPU notebook. Train the plate detector. Evaluate.
- [ ] M.5 Train the weapons detector. Evaluate on CCTV-like images.
- [ ] M.6 Train the fire and smoke detector. Evaluate.
- [ ] M.7 Train the hazard label and host detector. Evaluate.
- [ ] M.8 Publish weights and model cards (training data, licenses, metrics, failures) with SHA-256 hashes. Tell the backend owner the URLs for `download_weights.py`.
- [ ] M.9 Build the labeled redaction evaluation set (faces and plates at several sizes) and negative clips for false alarms per hour. Consented or licensed material only.
- [x] M.10 `ml/eval` scripts produce the metrics tables used by B5.12 and the README. Metric math is unit tested (`ml/eval/tests`); never run on real data. M.2 to M.9 and M.11 stay open (GPU, licensed or consented datasets, owner).
- [ ] M.11 At G2, list which classes have acceptable metrics. Others stay unavailable.
