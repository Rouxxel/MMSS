# MMSS Implementation Plan B: Frontend

> **Historical document.** The Kiroween hackathon ended on 2026-12-04. Remaining work is tracked in the project task backlog (GitHub issues #1-#78) per [documentation/specs/PRD.md](../specs/PRD.md). This file is kept for history.

| Field | Value |
| --- | --- |
| Owner | Partner (frontend) |
| Document version | 0.2 |
| Last updated | 2026-11-07 |
| Kiro spec | `.kiro/specs/mmss-frontend/` (phase-level tasks) |
| Partner plan | [IMPLEMENTATION_PLAN_BACKEND.md](IMPLEMENTATION_PLAN_BACKEND.md) |
| Related | [ROADMAP.md](../product/ROADMAP.md), [PRD.md](../product/PRD.md), [ARCHITECTURE.md](../technical/ARCHITECTURE.md) section 11, [API.md](../technical/API.md), [DATA_CONTRACTS.md](../technical/DATA_CONTRACTS.md), [DETECTION_PIPELINE.md](../technical/DETECTION_PIPELINE.md), [LIVE_SOURCES.md](../technical/LIVE_SOURCES.md), [SAFETY_AND_PRIVACY.md](../quality/SAFETY_AND_PRIVACY.md), [DEMO_SCENARIOS.md](../product/DEMO_SCENARIOS.md) |

This plan covers everything under `frontend/`, all frontend bugs and additions, the root README, the Kiro write-up, the demo video, and (if accepted) the model track.

## How to use this checklist

- Every subtask has a box. Change `[ ]` to `[x]` in the same commit as the work.
- A phase is done only when all its boxes are ticked and its demo works. Then tick the phase box in the progress table and in `.kiro/specs/mmss-frontend/tasks.md`.
- Subtask IDs are `F<phase>.<n>`. Use them in commit messages: `F2.6: zone editor keyboard support`.
- Read the listed skill before starting a subtask group. Skills are in `.kiro/skills/`.
- Build against mocks first. Switch each screen to the real API when the backend subtask in the dependency table lands.

## Progress

| Phase | Name | Dates | Done |
| --- | --- | --- | --- |
| 0 | Scaffold and Kiro setup | Nov 7 to 9 | [ ] |
| 1 | API layer, mocks, sessions | Nov 10 to 13 | [ ] |
| 2 | Workspace: upload, player, zones, run controls | Nov 12 to 16 | [ ] |
| 3 | Events and detection overlay | Nov 15 to 20 | [ ] |
| 4 | Incidents, investigation, review | Nov 19 to 23 | [ ] |
| 5 | Candidate classes UI | Nov 24 to 28 | [ ] |
| 6 | Verification and alerts UI | Nov 26 to 30 | [ ] |
| 7 | Live view, sources, login | Nov 28 to Dec 1 | [ ] |
| 8 | Polish, end-to-end, delivery | Nov 30 to Dec 2 | [ ] |
| 9 | Stretch (only if ahead) | n/a | [ ] |

Gates: **G1** Nov 23 core demo runs 10 times in a row. **G2** Nov 29 go/no-go per specialist class and for live. **G3** Nov 30 feature freeze.

## Ownership map

Both people push directly to `main`. File ownership replaces pull-request review. Never edit a file you do not own; ask the owner.

| Path | Owner | The other person |
| --- | --- | --- |
| `frontend/**` (including `Dockerfile`, `.gitignore`, `.dockerignore`) | Frontend | Never edits |
| `.kiro/specs/mmss-frontend/`, frontend hooks, frontend skills | Frontend | |
| Root `README.md`, `documentation/KIRO_WRITEUP.md`, `documentation/product/*` | Frontend | Sends notes |
| Demo video and Devpost write-up | Frontend | Reviews |
| `ml/**` (model track) | Suggested: Frontend, to be confirmed (PRD OQ-7) | |
| `backend/**`, `config/detector_bank.json`, `contracts/openapi.json` | Backend | Reads only |
| Root `docker-compose.yml`, root `.gitignore`, `backend/.env.example` | Backend | Ask for changes |
| `.kiro/steering/*`, backend specs, hooks, and skills | Backend | Propose edits in chat |
| `documentation/technical/*`, `documentation/quality/*`, `documentation/technical/RUNTIME_AGENTS.md` | Backend | Send notes |
| `.kiro/hooks/safety-language-check.json`, `.kiro/hooks/redaction-guard.json`, `mmss-safety-review`, `mmss-team-workflow` | Shared | Tell the other person before editing |
| Demo footage | Both | Recorded together |

If the frontend needs a Compose change (for example an environment variable for `web`), ask the backend owner.

## Push rules

1. Run `git pull --rebase` before every push.
2. Keep commits small: one subtask each.
3. Never commit `.env` or secrets.
4. After pulling a change to `contracts/openapi.json`, run `npm run gen:api`, fix type errors, and commit the regenerated `lib/api/schema.ts`.
5. Never hand-edit generated API types.

## Dependencies on the backend plan

| Frontend subtask | Works on mocks from | Switch to the real API after |
| --- | --- | --- |
| F1.1 generated types | B0.19 | B0.19 |
| F1.7 sessions, Overview | F1.5 mocks | B1.1, B1.2 |
| F2.2 upload, F2.4 player | F1.5 mocks | B1.4, B1.5 |
| F2.6 zone editor | F1.5 mocks | B1.6, B1.8 |
| F2.7 run controls | F1.5 mocks | B2.5 |
| F3.1 status and events | F1.5 mocks | B2.5, B3.9 |
| F3.3 and F3.4 overlay | F1.5 mocks | B3.7 |
| F3.5 incident strip, F4.1 Incident Center | F1.5 mocks | B3.10 |
| F4.2 investigation | F1.5 mocks | B4.6 |
| F4.5 review | F1.5 mocks | B4.7 |
| F5.x candidate classes | F1.5 mocks | B3.3, B5.8 |
| F6.x verification and alerts | F1.5 mocks | B6.7, B6.9 |
| F7.x sources, live, login | F1.5 mocks | B7.3, B7.7, B7.10 |
| F8.x end-to-end | Real API | B8.3 |

Before B0.20 lands (about Nov 9), work on Phase 0 only.

## Resources to provide

| Resource | Needed by | Notes |
| --- | --- | --- |
| Design references (dashboards you like, palette, logo) | F0.3 | Optional. Without them, follow blueprint section 9.5. |
| Demo footage and inert props | F2.2, F3.4, F8.9 | Recorded together |
| A local font file (or use system fonts) | F0.3 | No remote fonts |
| Screen recording tool | F8.9 | For the 3-minute video |
| Devpost account and project page | F8.9 | Submit by Dec 3 |
| Decision on who owns the model track | M.1 | PRD OQ-7 |

## Skills by phase

| Phase | Skills |
| --- | --- |
| 0 | `mmss-nextjs-app`, `mmss-ui-design`, `mmss-frontend-testing`, `mmss-team-workflow` |
| 1 | `mmss-api-client`, `mmss-ui-design` |
| 2 | `mmss-nextjs-app`, `mmss-api-client`, `mmss-video-overlay`, `mmss-frontend-testing` |
| 3 | `mmss-api-client`, `mmss-video-overlay`, `mmss-frontend-testing` |
| 4 | `mmss-ui-design`, `mmss-api-client`, `mmss-safety-review` |
| 5 | `mmss-ui-design`, `mmss-video-overlay`, `mmss-safety-review` |
| 6 | `mmss-live-alerts-ui`, `mmss-ui-design`, `mmss-api-client` |
| 7 | `mmss-live-alerts-ui`, `mmss-api-client`, `mmss-nextjs-app` |
| 8 | `mmss-frontend-testing`, `mmss-safety-review`, `mmss-team-workflow` |

---

## Phase 0: Scaffold and Kiro setup (Nov 7 to 9)

Goal: a dark Next.js shell runs in Compose. This phase needs nothing from the backend.

- [ ] F0.1 Pull `main`. Read `.kiro/steering/`, your spec, and the skills. Open the Agent Hooks panel and confirm `frontend-checks` and `safety-language-check` load.
- [ ] F0.2 `create-next-app` (App Router, TypeScript strict, Tailwind, ESLint, no `src/`). Add shadcn/ui and lucide-react. Pin exact versions. Commit `package-lock.json`.
- [ ] F0.3 Dark theme tokens and local or system fonts. Status and priority colors always paired with text. Disable Next.js telemetry (`NEXT_TELEMETRY_DISABLED=1`).
- [ ] F0.4 `AppNav` and empty pages: Overview, Simulations, Incident Center, Alerts, Event Timeline, Sources, Settings. Add `loading.tsx` and `error.tsx` templates.
- [ ] F0.5 `next.config.ts` rewrite of `/api/:path*` to `API_ORIGIN`. `.env.local.example`.
- [ ] F0.6 `frontend/.gitignore`, `frontend/.dockerignore`, `frontend/Dockerfile` (standalone output, `node:24-slim`, port 3000).
- [ ] F0.7 Scripts: `dev`, `build`, `start`, `lint`, `typecheck`, `test`, `gen:api`, `e2e`. Vitest setup with a navigation render test.
- [ ] F0.8 Ask the backend owner to enable the `web` service in Compose. Confirm `docker compose up` shows the shell at `localhost:3000`.

**Phase 0 demo:** the shell opens in Compose with the seven nav items.

---

## Phase 1: API layer, mocks, sessions (Nov 10 to 13)

Goal: typed, validated data access that works with mocks or the real API, and the first real screens.

- [ ] F1.1 `npm run gen:api` from `../contracts/openapi.json`. Commit `lib/api/schema.ts`.
- [ ] F1.2 `client.ts` with `ApiError` from `problem+json`. Error message table for every `type` in API.md section 3 (including the v0.2 types). 401 handling hook.
- [ ] F1.3 Zod schemas for Session, Video, Zone, Run, Detection (with `object_group`, `class_name`, `attached_to`), Event, Incident, Finding, Report, Review. Typed against the generated types.
- [ ] F1.4 TanStack Query provider, query key factory, hooks for sessions, runs, status, events, detections, incidents.
- [ ] F1.5 MSW (browser and node) with typed fixtures from the warehouse demo and a simulated run driven by elapsed time. `NEXT_PUBLIC_API_MOCKS=true` turns it on.
- [ ] F1.6 Shared components: `ProvenanceBadge` (Observed, AI interpretation, AI interpretation (template), Human decision), `PriorityBadge` (with the disclaimer), `StatusBadge`, `TimeDisplay`, `PrivacyBadge` ("Privacy filter on"), `ClassBadge`.
- [ ] F1.7 Simulations list, create form (Zod rules from the contract), delete with confirmation. Overview from `/api/stats`.
- [ ] F1.8 Tests: Zod rejects bad data, `ApiError` mapping, badges render labels, time formatting, form validation, delete confirmation.

**Phase 1 demo:** the Overview page shows mocked stats through the full data path. After B1.1 and B1.2, create and delete sessions on the real API.

---

## Phase 2: Workspace: upload, player, zones, run controls (Nov 12 to 16)

Goal: upload a video, play it, draw a zone, and start a run.

- [ ] F2.1 Workspace layout and `SessionHeader` (name, camera, location, run selector placeholder, status, privacy badge).
- [ ] F2.2 Upload with XHR progress and a message for each problem type. Show the local-storage note and the LLM and vision-model sharing note. Metadata panel.
- [ ] F2.3 **Proxy test.** Upload a file of at least 100 MB through `localhost:3000` and compare sizes. Confirm Range seeking returns `206`. If it fails, try `proxyClientMaxBodySize`, then direct upload with CORS (ask the backend owner). Write the result here.
- [ ] F2.4 `VideoPlayer` with play, pause, seek, and a `seekTo` helper.
- [ ] F2.5 `lib/geometry.ts` (fit, transforms). fast-check P-9. Tests for wide and tall videos and clicks in the black bars.
- [ ] F2.6 `ZoneEditor` (add, drag, remove, minimum 3 and maximum 32 points, keyboard and numeric fallback). `ZoneRulesPanel` (alert on entry, dwell threshold, zone groups). Preset picker. `PUT /zones`. Inline `zone-invalid`.
- [ ] F2.7 `AnalysisControls`: sampling fps and thresholds (clamped), detector toggles from `/api/detectors` (with an "unavailable" state), start, cancel, progress bar with `role="progressbar"`.
- [ ] F2.8 Tests: upload errors, editor point operations, clamping, progress semantics.

**Phase 2 demo:** upload the demo clip, seek, draw a zone (or apply the preset), save, reload, start a run, watch progress.

---

## Phase 3: Events and detection overlay (Nov 15 to 20)

Goal: live event list and boxes synchronized with playback.

- [ ] F3.1 `useRunStatus` (polls while active) and `useEvents` (cursor merge) hooks. Pure `mergeEvents` with tests and a fast-check property (no duplicates, sorted).
- [ ] F3.2 `EventTimeline`: live list, click to seek, filters by type, track, zone, and object group.
- [ ] F3.3 Detection window loader with prefetch. `latestFrameAtOrBefore` and the stale cutoff. fast-check against a linear scan.
- [ ] F3.4 `DetectionOverlay` canvas with `requestVideoFrameCallback` and a fallback. Box label shows class text and `#id`. Zone polygon. Toggle.
- [ ] F3.5 `IncidentStrip` (status, priority, agent progress).
- [ ] F3.6 Run selector with the config snapshot. "Re-run with current settings".
- [ ] F3.7 Tests: polling stops when the run ends, letterbox scaling, stale cutoff.

**Phase 3 demo:** events appear live during a run, boxes follow people in the demo clip, an incident appears in the strip.

---

## Phase 4: Incidents, investigation, review (Nov 19 to 23)

Goal: gate G1. The whole zone demo works in the browser.

- [ ] F4.1 Incident Center with filters (status, priority, session) and the server's ordering. Short explanation, camera, video time.
- [ ] F4.2 Investigation view: summary, timeline, annotated evidence gallery, event records, rules triggered, agent cards, uncertainties, limitations, priority disclaimer.
- [ ] F4.3 Provenance labels derived from data (`generation.method`, source type), not from the component.
- [ ] F4.4 Markdown download. `analysis_incomplete` state shows partial findings and the error.
- [ ] F4.5 Review controls: acknowledge, dismiss with reason, annotate with note. Reviewer name in `localStorage`. Disabled for non-reviewable statuses. History labeled Human decision.
- [ ] F4.6 Event Timeline page (cross-session) and Settings page (read-only). Cut the Timeline page first if behind.
- [ ] F4.7 Loading, empty, and error states on every screen.
- [ ] F4.8 Tests: provenance per method, incomplete state, review validation, disabled states.
- [ ] F4.9 **G1:** walk the whole zone demo together with the backend owner. Run the Playwright draft once.

**Phase 4 demo:** upload, zone, run, incident, investigation, acknowledge with a note.

---

## Phase 5: Candidate classes UI (Nov 24 to 28)

Goal: show animals, weapon-like candidates, fire, smoke, and hazard labels clearly and honestly.

- [ ] F5.1 `ClassLegend` with toggles per group. Each entry has a text label and a color. Remember toggles in component state.
- [ ] F5.2 Label table: "Possible firearm-like object", "Possible bladed object", "Possible blunt object", "Smoke-like region", "Flame-like region", "Hazard label: radioactive", and so on. Keep it in one file. Copy lint test covers it.
- [ ] F5.3 Candidate details in events and incidents: detector, class, confidence, confirming frames, "attached to: drum", "overlaps the box of track #17".
- [ ] F5.4 Unavailable detector state in `AnalysisControls` and the legend ("No weights installed").
- [ ] F5.5 Redaction statistics on the run panel. Note on evidence frames: "Faces and plates are blurred."
- [ ] F5.6 Overlay colors never carry meaning alone. Labels always shown.
- [ ] F5.7 Tests: legend toggles, label table, candidate details render, copy lint (no prohibited words).

**Phase 5 demo:** a scripted clip shows each group with label, confidence, and host object. Toggle groups on and off.

---

## Phase 6: Verification and alerts UI (Nov 26 to 30)

Goal: the operator sees a verification and an alert and records a decision.

- [ ] F6.1 `VerificationCard`: method, model, "Automated check: confirmed | not confirmed | inconclusive | unavailable", description, visible evidence, alternative explanations. Detector agreement is Observed; model text is AI interpretation.
- [ ] F6.2 Alerts hooks (poll about every 2 s). `AlertBanner` mounted in the app layout, on every page, with level text. `aria-live` region. Sound toggle with an explicit "Enable sound" button (browsers block autoplay). Off by default or remembered.
- [ ] F6.3 Alerts page: list, filters (status, level), acknowledge with reviewer name and optional note.
- [ ] F6.4 `IncidentStrip` and the investigation view show the alert and verification state, and the text "Review recommended".
- [ ] F6.5 Settings shows `vlm_enabled`, model name, and `webhook_configured` (flags only).
- [ ] F6.6 Tests: banner persists across routes, acknowledgment records a Human decision and does not change the incident status, no color-only meaning, alert text equals the API message.

**Phase 6 demo:** a scripted candidate raises an alert on any page. Open it, read the verification, acknowledge.

---

## Phase 7: Live view, sources, login (Nov 28 to Dec 1)

Goal: add an authorized camera, test it, run it live, and watch blurred frames.

- [ ] F7.1 Login page, `useAuth`, 401 redirect, logout. Hidden when no token is required.
- [ ] F7.2 Sources page: list with health, create form with the required authorization checkbox and a password-style URL field, test connection with the redacted preview, delete with confirmation. Never show a full URL.
- [ ] F7.3 Create a live session by selecting a source.
- [ ] F7.4 `LiveImage`: poll `/live/frame` at the sampling rate, pause when the tab is hidden, handle `live-not-active`, show frame age.
- [ ] F7.5 Live controls and status panel: start, stop, fps, dropped frames, health badge, redaction counts.
- [ ] F7.6 Live events and alerts use the same hooks (cursor polling).
- [ ] F7.7 Live notices: authorization reminder, redaction note, retention period, "Detections are candidates".
- [ ] F7.8 MSW live mocks (frame, status, source health changes). Tests for the authorization checkbox, masked URLs, hidden-tab pause, 401 handling.

**Phase 7 demo:** add the simulator source, test it, start a live run, see blurred annotated frames and an alert, stop.

---

## Phase 8: Polish, end-to-end, delivery (Nov 30 to Dec 2)

- [ ] F8.1 Empty, loading, and error audit across all screens.
- [ ] F8.2 Accessibility pass: keyboard flow, focus rings, contrast, `aria-live` use, reduced motion.
- [ ] F8.3 Playwright walkthrough of the core demo with `LLM_ENABLED=false`. `--repeat-each=10` all pass.
- [ ] F8.4 Playwright expanded walkthrough on scripted detections (candidate, alert, acknowledge). Optional.
- [ ] F8.5 Copy lint test against the shared prohibited-term list.
- [ ] F8.6 Root `README.md`: overview, setup, testing, data storage and deletion, privacy and redaction, camera authorization, limitations, licenses, measured metrics.
- [ ] F8.7 `documentation/KIRO_WRITEUP.md`: specs, steering, hooks, and skills actually used, with examples from both people.
- [ ] F8.8 Update `documentation/product/DEMO_SCENARIOS.md` to match the real flow.
- [ ] F8.9 Record the 3-minute video by Dec 2. Check every frame for unblurred faces and plates. Submit on Devpost by Dec 3.

## Phase 9: Stretch (only after G1 and G2)

- [ ] F9.1 Run comparison view.
- [ ] F9.2 Multiple zones in the editor.

---

## Model track (`ml/`), if accepted

Same checklist as `M.1` to `M.11` in the backend plan. If you take it:

- [ ] M.0 Confirm ownership with the backend owner (PRD OQ-7) and update both plans.
- [ ] M.1 to M.11: follow the backend plan, section "Model track". Read `mmss-specialist-detection` first.
