# Implementation Plan: MMSS Backend

Tasks match B1 to B15 in `documentation/plans/IMPLEMENTATION_PLAN_BACKEND.md`. Check off each task when its tests pass and its demo works.

- [ ] 1. Repository foundation and `.kiro` setup (B1)
  - Confirm `.kiro/steering/`, `.kiro/specs/mmss-backend/`, and `.kiro/hooks/` are committed; open the Agent Hooks panel to confirm hooks load
  - Remove `test_*.py` and `*_test.py` from `backend/.gitignore`
  - Delete example routers, `example_item_service.py`, and `models_example.py`
  - Remove Redis from `root_endpoint.py`, `main.py`, `src/resources/cache/`, and `requirements.txt`
  - Move health to `/api/health` via `config_file.json`
  - Write root `docker-compose.yml` (`db`, `api` on `127.0.0.1:8000`, commented `web` placeholder, volumes `mmss-db` and `mmss-data`) and root `.env.example`
  - Update `backend/DOCKERFILE`: health check at `/api/health`, migrations before start, `/data` owned by `appuser`, `HOST` env override defaulting to `127.0.0.1`
  - Test: `tests/integration/test_health.py`
  - _Requirements: 11.1, 11.2, 11.6_

- [ ] 2. Core infrastructure (B2)
  - Add pinned `sqlalchemy`, `alembic`, `psycopg[binary]`, `python-multipart`, `python-ulid`; create `requirements-dev.txt`
  - `settings.py`; `"mmss"` section in `config_file.json`
  - SQLAlchemy engine; Alembic migration `0001` for `sessions`; run migrations on `api` start
  - `src/utils/ids.py` and `src/utils/problem_details.py` with `MmssError` and global handlers
  - Rate limits: polling 600/min, upload 10/min
  - `tests/conftest.py` with temp `DATA_DIR`, test database, `TestClient`
  - Tests: problem details for 404, 422, 429, custom error; ID prefixes and ordering
  - _Requirements: 11.1, 11.3, 11.5, 12.5_

- [ ] 3. Contract skeleton (B3)
  - All Pydantic models and enums from DATA_CONTRACTS in `src/models/`
  - All 14 router files with typed `response_model`, returning fixtures from `tests/fixtures/contract_examples.py`
  - `scripts/export_openapi.py` writes `contracts/openapi.json`
  - Tell the partner the contract is frozen at v1.0
  - Tests: P-12 round-trip; `extra="forbid"` rejection; openapi snapshot
  - _Requirements: 11.1, 12.5_

- [ ] 4. Sessions, stats, system (B4)
  - `sessions_service.py` CRUD with pagination
  - Cascade delete plus storage removal with `secure_file_io.set_allowed_root(DATA_DIR)`
  - `/api/stats`, `/api/system` without secrets
  - Tests: CRUD; delete removes directory; field validation
  - _Requirements: 1.1, 1.2, 1.3, 1.4, 1.5, 11.3, 11.4_

- [ ] 5. Video upload, metadata, streaming, preview frame (B5)
  - Add `opencv-python-headless`; chunked upload with limits; probe; timestamp source; `videos` migration
  - Range streaming (verify Starlette `FileResponse`, else custom handler); `preview-frame`
  - Tests: fixture MP4 via `cv2.VideoWriter`; 413, 415, 422, 409; metadata; 206 range
  - _Requirements: 2.1, 2.2, 2.3, 2.4, 2.5, 2.6, 2.7, 2.8, 2.9_

- [ ] 6. Zones and scenario presets (B6)
  - Add `shapely`; `src/zones/geometry.py`; `zones` migration
  - `PUT /zones` (exactly one zone), `GET /zones`, session becomes `ready`
  - `scenarios/warehouse-demo.json` and `GET /api/scenarios`
  - Tests: geometry unit tests; P-8, P-9
  - _Requirements: 4.1, 4.2, 4.3, 4.4, 4.5, 4.6_

- [ ] 7. Job queue, worker, analysis runs without detection (B7)
  - Migrations for `jobs`, `analysis_runs`, `frames`
  - `src/jobs/` claim, heartbeat, sweep, cancel; `worker.py` with two loops
  - `src/video/` source protocol, file and synthetic sources, sampler, frame JPEGs, progress
  - `POST /analyze`, `POST /runs/{id}/cancel`, `/status`, `/runs`, `/frames/{n}`
  - Add `worker` service to Compose
  - Tests: P-1; claim, heartbeat, sweep; run lifecycle; cancel keeps progress
  - _Requirements: 1.6, 3.1, 3.2, 6.1, 6.2, 6.3, 6.4, 6.5, 6.6, 6.7_

- [ ] 8. Detector adapter and performance spike (B8)
  - Add `rfdetr`, CPU `torch`, `supervision`, `trackers`
  - `Detector` protocol, `RFDetrDetector`, `FakeDetector`; `Tracker` protocol, ByteTrack adapter, `PassthroughTracker`
  - `scripts/benchmark_detector.py`; record results in TECH_STACK and `backend/MODEL_LICENSES.md`; weights downloaded at build
  - Tests: box scaling; scripted fake detector; `slow` real-model smoke test
  - _Requirements: 3.3, 3.4, 3.5, 12.1_

- [ ] 9. Detections and tracking in the pipeline (B9)
  - Wire detector and tracker into the worker; tracker fps = `sampling_fps`
  - Migrations for `detections` and `tracks` with statistics
  - `GET /detections` windows (60 s max, empty frames included)
  - Annotated frames with caching
  - Tests: FakeDetector integration; window limit; annotated cache
  - _Requirements: 3.3, 3.4, 3.6, 3.7, 9.2, 9.3_

- [ ] 10. Events (B10)
  - `track_lifecycle.py`, `zone_state_machine.py`, `emitter.py`; `events` migration
  - `GET /events?after_sequence=` with filters
  - Import check: `events/` and `zones/` never import `llm/`
  - Resolve two spec gaps with failing tests first (event numbering watermark, dwell during exit-pending) and update ARCHITECTURE.md; see the `mmss-zones-events` skill
  - Tests: P-2 to P-7; scenarios S-1, S-2, S-5, S-8
  - _Requirements: 5.1, 5.2, 5.3, 5.4, 5.5, 5.6_

- [ ] 11. Incident rules (B11)
  - `src/incidents/rules.py` with upgrade logic; `incidents` migration with unique key
  - Close sets `pending_analysis` and enqueues `investigate_incident` (temporary `analysis_incomplete` until task 12)
  - Cancel and video end close open incidents
  - Session incidents, `/api/incidents` with filters and ordering, incident detail
  - Tests: rule units; INV-7; P-5; scenarios S-3, S-3b, S-3c, S-4, S-7
  - _Requirements: 6.3, 7.1, 7.2, 7.3, 7.4, 7.5_

- [ ] 12. Orchestrator, deterministic agents, evidence, reports (B12)
  - `src/orchestration/` with context builders and step failure rules
  - Vision, Behavior, Risk (`policy-v1`), Investigator cores and templates
  - `src/investigation/` timeline, evidence selection, report, Markdown
  - Migrations for `agent_findings`, `reports`, `incident_events`; `GET /report`
  - Tests: agent signals; priority boundaries; P-13; P-14; template snapshots; PROH-8; agent failure; scenario S-6
  - _Requirements: 8.1, 8.2, 8.5, 8.6, 8.7, 8.9, 9.1, 9.4, 9.5, 9.6, 12.2_

- [ ] 13. Human review (B13)
  - `reviews` migration (append-only); `POST /review` with validation and transitions
  - Reviews included in reports at read time
  - Tests: all transitions; 422 for missing reason or note; 409 for non-reviewable statuses
  - _Requirements: 10.1, 10.2, 10.3, 10.4, 10.5_

- [ ] 14. LLM layer (B14)
  - Add `openai`; `LLMClient`, `OpenAICompatibleClient`, `StubClient`, grounding validator, `prohibited_terms.py`
  - Versioned prompts in `src/agents/prompts/`
  - Enable LLM layer in Behavior, Risk, Investigator when `LLM_ENABLED=true`
  - Choose default model (OQ-5) and record it
  - Tests: P-10; P-11; fallback after two ungrounded responses; timeout
  - _Requirements: 8.3, 8.4, 8.7, 8.8, 12.2_

- [ ] 15. Hardening, real-video scenarios, docs (B15)
  - `slow` real-video scenario tests within ±1.0 s
  - Demo clip passes 10 consecutive identical runs
  - Structured logs with `session_id`, `run_id`, `incident_id`
  - Update ARCHITECTURE sections 4 and 14, TECH_STACK, TESTING_STRATEGY; write `sample-videos/README.md`
  - Final pinned versions
  - _Requirements: 11.7, 12.1, 12.3, 12.4_
