# Implementation Plan: MMSS Backend

Subtasks live in `documentation/plans/IMPLEMENTATION_PLAN_BACKEND.md`, each with its own `[ ]` box. This file tracks phases only. Tick a phase here when every subtask in the plan is `[x]` and the phase demo works.

Skills for each phase are listed in the plan. Read them before starting.

- [x] 1. Phase 0: Foundation and contract (Nov 7 to 9), subtasks B0.1 to B0.20
  - Repo cleanup, Docker and compose, core infrastructure, contract models and stub routers, `contracts/openapi.json`, contract freeze message (M0)
  - Demo: `docker compose up db api` serves `/api/docs` with every endpoint
  - _Requirements: 11.1, 11.2, 11.3, 11.5, 11.6, 12.5_

- [x] 2. Phase 1: Sessions, video, zones (Nov 10 to 13), subtasks B1.1 to B1.9
  - Sessions CRUD and delete, stats and system, upload and probe, Range streaming, zones and presets
  - Demo: create a session, upload the clip, play it, apply the preset
  - _Requirements: 1.1 to 1.6, 2.1 to 2.9, 4.1 to 4.6_

- [x] 3. Phase 2: Jobs, sampling, redaction (Nov 12 to 16), subtasks B2.1 to B2.17
  - Job queue and worker, sampler, run endpoints, `RedactedFrame`, face and plate redaction, fail-closed behavior, redacted frame store and endpoints, leak test, benchmark
  - Demo: a run on the clip saves blurred frames, progress moves, cancel works
  - _Requirements: 3.1, 3.2, 6.1 to 6.7, 13.1 to 13.7_

- [x] 4. Phase 3: Detection, events, incidents (Nov 15 to 20), subtasks B3.1 to B3.13
  - Detector bank and `general` adapter, benchmark spike, per-group trackers, pipeline wiring, detections endpoint, zone state machine, event emitter with watermark, zone incident rules, policy P-1 to P-3
  - Resolve spec gaps G-1 and G-2 with failing tests first
  - Demo: boxes, events at the expected times, one open incident on the demo clip
  - _Requirements: 3.3 to 3.7, 5.1 to 5.6, 7.1 to 7.5, 12.1, 12.3_

- [ ] 5. Phase 4: Agents, reports, review (Nov 19 to 23), subtasks B4.1 to B4.11
  - Orchestrator, Vision, Behavior, Risk, Investigator, report, review, text LLM layer, grounding validator, G1 check (10 identical runs)
  - Demo: the incident reaches `awaiting_human_review` with blurred evidence and a report. **Gate G1.**
  - _Requirements: 8.1 to 8.9, 9.1 to 9.6, 10.1 to 10.5, 12.2, 12.4_

- [ ] 6. Phase 5: Specialist detection (Nov 24 to 28), subtasks B5.0 to B5.13
  - Decision OD-1, class registry, k-of-m confirmation, animals, weapons, hazards, signs adapters, association, candidate rules, policy-v2, wording tests, measured metrics per adapter
  - Do not start before G1 passes
  - Demo: a scripted clip shows each group with label, confidence, host object
  - _Requirements: 14.1 to 14.10_

- [x] 7. Phase 6: Verification and alerts (Nov 26 to 30), subtasks B6.1 to B6.12
  - Second-opinion detector, vision client, validator, Visual Verification agent, `verify_incident` job, alert templates and dispatcher, webhook, latency measurement
  - Demo: a candidate raises an alert, the operator acknowledges, no external call without the webhook
  - _Requirements: 15.1 to 15.8_

- [x] 8. Phase 7: Live sources (Nov 28 to Dec 1), subtasks B7.1 to B7.12 (B7.13 open: needs a real camera)
  - Live gate, secrets, sources CRUD, RTSP reader, live run job, live endpoints, pre-roll evidence, retention, access gate, RTSP simulator
  - Demo: a live run from the simulator shows blurred annotated frames and an alert
  - _Requirements: 16.1 to 16.10_

- [ ] 9. Phase 8: Hardening and delivery (Nov 30 to Dec 2), subtasks B8.1 to B8.9 (B8.1, B8.3 to B8.8 done; B8.2 and B8.9 open)
  - Real-footage scenarios, redaction report, 10 identical offline runs, logs, performance table, docs sync, final pins, safety review, no unblurred faces or plates anywhere
  - _Requirements: 11.7, 12.1 to 12.5_

- [x] 10. Phase 9: Stretch (only after G1 and G2), subtasks B9.1 to B9.3 (all done; B9.1 resolved as option (b), see BACKEND_REMAINING_WORK.md section 5)
  - Zone incident second-opinion check (not a model-requested tool), run comparison, multiple zones

- [ ] 11. Model track (`ml/`), subtasks M.1 to M.11
  - Dataset audit and licenses, class mapping, GPU training for plates, weapons, fire and smoke, signs and hosts, model cards and hashes, redaction evaluation set, evaluation scripts, G2 decision per class
  - _Requirements: 14.2, 14.3, 13.4_
