# Implementation Plan: MMSS Frontend

Tasks match F1 to F12 in `documentation/plans/IMPLEMENTATION_PLAN_FRONTEND.md`. Each task notes when it can switch from mocks to the real API. Check off each task when its tests pass and its demo works.

- [ ] 1. Scaffold, theme, shell, and `.kiro` frontend setup (F1)
  - Next.js App Router, TypeScript strict, Tailwind, shadcn/ui, lucide-react; npm with committed lockfile
  - Dark theme tokens; status and priority colors paired with text labels
  - Navigation and empty pages for Overview, Simulations, Incident Center, Event Timeline, Settings
  - `next.config` rewrite of `/api/*` to `API_ORIGIN` (`http://api:8000` in Compose, `http://localhost:8000` locally)
  - `frontend/.gitignore`, `frontend/Dockerfile` (node:24-slim, port 3000); scripts `lint`, `typecheck`, `test`
  - Ask the backend owner to enable the `web` service in Compose; open the Agent Hooks panel to confirm hooks load
  - Set `NEXT_TELEMETRY_DISABLED=1`; use local or system fonts
  - Test: navigation render test
  - Needs from backend: nothing
  - _Requirements: 1.1, 1.2, 1.3, 1.5, 2.5_

- [ ] 2. API layer, mocks, shared display components (F2)
  - `npm run gen:api` from `../contracts/openapi.json`
  - Commit the generated `lib/api/schema.ts` (Docker build cannot see `../contracts`)
  - `client.ts` with `ApiError` from `problem+json`; Zod schemas; TanStack Query provider and hooks
  - MSW handlers and `simulated-run.ts`, enabled with `NEXT_PUBLIC_API_MOCKS=true`
  - `ProvenanceBadge`, `PriorityBadge` (with disclaimer), `StatusBadge`, `TimeDisplay`
  - Tests: Zod rejection; `ApiError` mapping; badges; time formatting
  - Needs from backend: B3 (contract)
  - _Requirements: 2.1, 2.2, 2.3, 2.4, 9.3, 9.4_

- [ ] 3. Sessions list, create, delete, Overview (F3)
  - `/simulations` table with delete confirmation
  - `/simulations/new` form with Zod rules from the contract
  - `/` Overview from `/api/stats`
  - Tests: form validation; delete confirmation
  - Real API after: B4
  - _Requirements: 3.1, 3.2, 3.3, 3.4_

- [ ] 4. Workspace, upload, and video player (F4)
  - Workspace layout per design
  - Upload with progress and per-type errors; local storage and LLM-sharing notes
  - Metadata panel; `VideoPlayer` with play, pause, seek
  - Test a 100 MB+ upload and Range seeking through the `/api/*` proxy; fall back to `proxyClientMaxBodySize` or direct upload with CORS if needed
  - Tests: upload error states; metadata rendering
  - Real API after: B5
  - _Requirements: 4.1, 4.2, 4.3, 4.4, 4.5_

- [ ] 5. Zone editor and presets (F5)
  - `lib/geometry.ts` transforms
  - `ZoneEditor` add, move, remove, close; 3 to 32 points
  - `ZoneRulesPanel`; preset picker; `PUT /zones`; inline `zone-invalid`
  - Tests: fast-check P-9; editor point operations
  - Real API after: B6
  - _Requirements: 5.1, 5.2, 5.3, 5.4, 5.5_

- [ ] 6. Analysis controls, progress, live event timeline (F6)
  - `AnalysisControls` with clamped inputs, start, cancel, progress bar
  - Polling rules from the design; stop when inactive
  - `EventTimeline` merge by sequence, click to seek, filters
  - Tests: merge has no duplicates and keeps order; polling stops
  - Real API after: B7 (progress), B10 (events)
  - _Requirements: 6.1, 6.2, 6.3, 6.4, 6.5, 6.6, 6.7_

- [ ] 7. Detection overlay (F7)
  - `DetectionOverlay` canvas; windowed loading and prefetch
  - Binary-search lookup and stale cutoff; `requestVideoFrameCallback` with fallback
  - Zone polygon; overlay toggle; "#<id>" labels only
  - Tests: frame lookup; stale cutoff; letterbox scaling
  - Real API after: B9
  - _Requirements: 7.1, 7.2, 7.3, 7.4_

- [ ] 8. Incident strip and Incident Center (F8)
  - `IncidentStrip` with status, review priority, agent progress
  - `/incidents` with filters and server ordering
  - Tests: filter query parameters; badges
  - Real API after: B11
  - _Requirements: 8.1, 8.2, 8.3_

- [ ] 9. Investigation view and report (F9)
  - Summary, timeline, evidence gallery, events, rules, agent cards, uncertainties, limitations, disclaimer
  - Provenance labels per design mapping; click to seek
  - Markdown download; `analysis_incomplete` state
  - Tests: provenance per generation method; incomplete state
  - Real API after: B12
  - _Requirements: 9.1, 9.2, 9.3, 9.4, 9.5, 9.6_

- [ ] 10. Review controls (F10)
  - Acknowledge, Dismiss with reason, Annotate with note
  - Reviewer name in `localStorage`; disabled states; history labeled Human decision
  - Tests: validation; disabled states; history order
  - Real API after: B13
  - _Requirements: 10.1, 10.2, 10.3, 10.4, 10.5_

- [ ] 11. Run selector, Event Timeline page, Settings (F11)
  - Run selector with config snapshot; "Re-run with current settings"
  - `/timeline` across sessions (cut first if behind)
  - `/settings` read-only from `/api/system`
  - Tests: switching runs reloads detections, events, incidents
  - Real API after: B12, B13
  - _Requirements: 11.1, 11.2, 11.3, 11.4, 11.5_

- [ ] 12. Polish, end-to-end test, docs, demo (F12)
  - Empty, loading, error states; keyboard focus; contrast check
  - Playwright demo walkthrough, 10 passes in a row with `LLM_ENABLED=false`
  - Root `README.md`; `documentation/KIRO_WRITEUP.md`; update `documentation/product/DEMO_SCENARIOS.md`
  - Record the 3-minute video by Dec 2; submit on Devpost by Dec 3
  - Real API after: B15
  - _Requirements: 1.4, 12.1, 12.2, 12.3_
