# Implementation Plan: MMSS Frontend

Subtasks live in `documentation/plans/IMPLEMENTATION_PLAN_FRONTEND.md`, each with its own `[ ]` box. This file tracks phases only. Tick a phase here when every subtask in the plan is `[x]` and the phase demo works.

Skills for each phase are listed in the plan. Read them before starting. Build against mocks first; switch to the real API after the backend subtask named in the plan's dependency table.

- [ ] 1. Phase 0: Scaffold and Kiro setup (Nov 7 to 9), subtasks F0.1 to F0.8
  - Next.js shell, dark theme, nav (Overview, Simulations, Incident Center, Alerts, Event Timeline, Sources, Settings), rewrites, Dockerfile, test setup, telemetry off
  - Demo: the shell runs in Compose
  - _Requirements: 1.1, 1.2, 1.3, 1.5, 2.5_

- [ ] 2. Phase 1: API layer, mocks, sessions (Nov 10 to 13), subtasks F1.1 to F1.8
  - Generated types committed, client and `ApiError`, Zod, TanStack Query, MSW simulated run, shared badges (including privacy badge), sessions and Overview
  - Demo: Overview shows mocked stats; sessions work on the real API after B1.1
  - _Requirements: 1.4, 2.1 to 2.4, 3.1 to 3.4_

- [ ] 3. Phase 2: Workspace: upload, player, zones, run controls (Nov 12 to 16), subtasks F2.1 to F2.8
  - Workspace layout, upload with progress, proxy test for large uploads and Range, player, geometry, zone editor and rules, analysis controls with detector toggles
  - Demo: upload, draw a zone, start a run, watch progress
  - _Requirements: 4.1 to 4.5, 5.1 to 5.5, 6.1 to 6.4_

- [ ] 4. Phase 3: Events and detection overlay (Nov 15 to 20), subtasks F3.1 to F3.7
  - Status and event hooks, event timeline with filters, windowed detections, binary-search overlay, incident strip, run selector
  - Demo: live events, boxes follow people, an incident appears
  - _Requirements: 6.5 to 6.7, 7.1 to 7.4, 8.1, 11.1 to 11.3_

- [ ] 5. Phase 4: Incidents, investigation, review (Nov 19 to 23), subtasks F4.1 to F4.9
  - Incident Center, investigation view, provenance labels, Markdown download, review controls, Timeline and Settings pages, states, G1 walkthrough
  - Demo: the whole zone demo in the browser. **Gate G1.**
  - _Requirements: 8.2, 8.3, 9.1 to 9.6, 10.1 to 10.5, 11.4, 11.5, 12.1_

- [ ] 6. Phase 5: Candidate classes UI (Nov 24 to 28), subtasks F5.1 to F5.7
  - Class legend, label table, candidate details, unavailable detector state, redaction statistics, copy lint
  - Do not start before G1 passes
  - Demo: each class shown with label, confidence, host object
  - _Requirements: 13.1 to 13.6_

- [ ] 7. Phase 6: Verification and alerts UI (Nov 26 to 30), subtasks F6.1 to F6.6
  - Verification card, alert banner on every page, sound toggle, Alerts page, acknowledgment as a Human decision
  - Demo: a candidate raises an alert on any page, the operator acknowledges
  - _Requirements: 14.1 to 14.7_

- [ ] 8. Phase 7: Live view, sources, login (Nov 28 to Dec 1), subtasks F7.1 to F7.8
  - Login, Sources page with authorization checkbox and masked URLs, live session creation, live image, live controls and status, live notices
  - Demo: add the simulator source, test it, run live, stop
  - _Requirements: 15.1 to 15.8_

- [ ] 9. Phase 8: Polish, end-to-end, delivery (Nov 30 to Dec 2), subtasks F8.1 to F8.9
  - State audit, accessibility pass, Playwright 10 passes, copy lint, README, Kiro write-up, demo doc, recording with a frame-by-frame check for unblurred faces and plates, Devpost
  - _Requirements: 1.4, 12.1 to 12.3_

- [ ] 10. Phase 9: Stretch (only after G1 and G2), subtasks F9.1 to F9.2
  - Run comparison view, multiple zones in the editor

- [ ] 11. Model track (`ml/`), if accepted, subtasks M.0 to M.11
  - Same as the backend plan's model track
