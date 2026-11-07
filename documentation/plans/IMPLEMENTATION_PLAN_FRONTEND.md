# MMSS Implementation Plan B: Frontend

| Field | Value |
| --- | --- |
| Owner | Partner (frontend) |
| Document version | 0.1 |
| Last updated | 2026-11-07 |
| Kiro spec | `.kiro/specs/mmss-frontend/` |
| Partner plan | [IMPLEMENTATION_PLAN_BACKEND.md](IMPLEMENTATION_PLAN_BACKEND.md) |
| Related | [PRD.md](../product/PRD.md), [ARCHITECTURE.md](../technical/ARCHITECTURE.md) section 10, [API.md](../technical/API.md), [DATA_CONTRACTS.md](../technical/DATA_CONTRACTS.md), [SAFETY_AND_PRIVACY.md](../quality/SAFETY_AND_PRIVACY.md), [DEMO_SCENARIOS.md](../product/DEMO_SCENARIOS.md) |

This plan covers everything under `frontend/`, all frontend bugs and additions, the root README, the Kiro write-up, and the demo video.

---

## 1. Ownership map

Both people push directly to `main`. File ownership replaces pull-request review. Never edit a file you do not own; ask the owner.

| Path | Owner | The other person |
| --- | --- | --- |
| `frontend/**` (including `frontend/Dockerfile`, `frontend/.gitignore`) | Frontend | Never edits |
| `.kiro/specs/mmss-frontend/`, `.kiro/hooks/frontend-checks.json` | Frontend | |
| `.kiro/skills/` frontend skills: `mmss-nextjs-app`, `mmss-api-client`, `mmss-video-overlay`, `mmss-ui-design`, `mmss-frontend-testing` | Frontend | |
| Root `README.md`, `documentation/KIRO_WRITEUP.md`, `documentation/product/DEMO_SCENARIOS.md` | Frontend | Sends notes |
| Demo video and Devpost write-up | Frontend | Reviews |
| `backend/**` | Backend | Never edits |
| `contracts/openapi.json` (generated) | Backend | Reads only |
| Root `docker-compose.yml`, root `.env.example`, root `.gitignore` | Backend | Ask for changes |
| `.kiro/steering/*` | Backend | Propose edits in chat |
| `.kiro/skills/` backend skills (`mmss-fastapi`, `mmss-pydantic-contracts`, `mmss-database-jobs`, `mmss-video-pipeline`, `mmss-detection-tracking`, `mmss-zones-events`, `mmss-llm-agents`, `mmss-backend-testing`, `mmss-docker-compose`) | Backend | Propose edits in chat |
| `scenarios/*.json`, `sample-videos/README.md` | Backend | Reads only |
| `.kiro/hooks/safety-language-check.json` | Shared | Tell the other person before editing |
| `.kiro/skills/mmss-safety-review`, `.kiro/skills/mmss-team-workflow` | Shared | Tell the other person before editing |
| Demo footage | Both | Recorded together |

If the frontend needs a Compose change (for example an environment variable for `web`), ask the backend owner to add it.

## 2. Push rules

1. Run `git pull --rebase` before every push.
2. Keep commits small: one task step each.
3. Never commit `.env` or secrets.
4. After pulling a change to `contracts/openapi.json`, run `npm run gen:api` and fix any type errors before pushing.
5. Never hand-edit generated API types.

## 3. Shared milestones

| Milestone | Date | Backend delivers | Frontend delivers |
| --- | --- | --- | --- |
| M0 Contract | Nov 9 | B1 to B3: `contracts/openapi.json`, stub endpoints, steering | F1: shell running in Compose |
| M1 Foundation | Nov 11 | B4, B8 spike results | F2, F3 on the real sessions API |
| M2 Video | Nov 17 | B5 to B10 | F4 to F7 |
| M3 Incidents | Nov 23 | B11 to B13 | F8 to F10 |
| M4 Product | Nov 29 | B14, B15 | F11, F12 (except recording) |
| Freeze | Nov 30 | Bug fixes only | Bug fixes, record video Dec 2, submit Dec 3 |

The dependency diagram for both plans is in [IMPLEMENTATION_PLAN_BACKEND.md](IMPLEMENTATION_PLAN_BACKEND.md) section 4. The short version:

| Frontend task | Works on mocks from | Switches to the real API after |
| --- | --- | --- |
| F1 | n/a (no API needed) | n/a |
| F2 | B3 (`contracts/openapi.json`) | B3 |
| F3 | F2 mocks | B4 |
| F4 | F2 mocks | B5 |
| F5 | F2 mocks | B6 |
| F6 | F2 mocks | B10 (progress after B7) |
| F7 | F2 mocks | B9 |
| F8 | F2 mocks | B11 |
| F9 | F2 mocks | B12 |
| F10 | F2 mocks | B13 |
| F11 | F2 mocks | B12, B13 |
| F12 | Real API | B15 |

Before B3 lands (about Nov 9), work on F1 only.

## 4. Target layout

```text
frontend/
  app/                       routes from ARCHITECTURE 10.1
  components/ui/             shadcn components
  components/                ProvenanceBadge, PriorityBadge, StatusBadge, TimeDisplay
  features/
    overview/ sessions/ workspace/ incidents/ investigation/ timeline/ settings/
  lib/api/                   generated types, client, Zod schemas, query hooks
  lib/geometry.ts            coordinate transforms
  mocks/                     MSW handlers and fixtures
  e2e/                       Playwright
  Dockerfile  .gitignore  package.json  package-lock.json
```

## 5. Resources to provide

| Resource | Needed by | Notes |
| --- | --- | --- |
| Design references (dashboards you like, color palette, logo) | F1 | Optional. Without them, follow blueprint section 9.5. |
| Demo footage | F4, F7, F12 | Recorded together with the backend owner. |
| Screen recording tool and settings | F12 | For the 3-minute video. |
| Devpost account and project page | F12 | Submit by Dec 3. |

## 6. Kiro setup notes

- Read `.kiro/steering/` before starting. The backend owner maintains it; propose changes in chat.
- Hooks are in `.kiro/hooks/`. Open Kiro's **Agent Hooks** panel once after pulling to confirm each hook loads. If one does not load or the format differs in your Kiro version, recreate it in that panel with the same trigger and prompt.
- Check off tasks in `.kiro/specs/mmss-frontend/tasks.md` as you finish them.

- Skills live in `.kiro/skills/<name>/SKILL.md`. Kiro loads a skill when your request matches its description, or you can name it in chat. Read the matching skill before you start a task.

### Skills by task

| Task | Skills |
| --- | --- |
| F1 | `mmss-nextjs-app`, `mmss-ui-design`, `mmss-frontend-testing` |
| F2 | `mmss-api-client`, `mmss-ui-design` |
| F3 | `mmss-api-client`, `mmss-ui-design` |
| F4 | `mmss-nextjs-app`, `mmss-api-client`, `mmss-video-overlay` |
| F5 | `mmss-video-overlay`, `mmss-frontend-testing` |
| F6 | `mmss-api-client`, `mmss-frontend-testing` |
| F7 | `mmss-video-overlay` |
| F8 | `mmss-api-client`, `mmss-ui-design` |
| F9 | `mmss-ui-design`, `mmss-safety-review` |
| F10 | `mmss-ui-design`, `mmss-api-client` |
| F11 | `mmss-api-client`, `mmss-ui-design` |
| F12 | `mmss-frontend-testing`, `mmss-safety-review`, `mmss-team-workflow` |
- Keep notes of how you used specs, steering, and hooks. They feed `documentation/KIRO_WRITEUP.md` in F12.

---

## 7. Tasks

### Task F1: Scaffold, theme, shell, and `.kiro` frontend setup

- **Objective:** a running Next.js shell inside Compose.
- **Guidance:**
  - Next.js App Router, TypeScript `strict`, Tailwind, shadcn/ui, lucide-react. Node.js 24 LTS, npm with a committed lockfile.
  - Dark theme tokens following blueprint section 9.5. Status and priority colors always paired with a text label (NFR-11).
  - Navigation: Overview, Simulations, Incident Center, Event Timeline, Settings, each with an empty page.
  - `next.config` rewrites `/api/*` to `http://api:8000` in Compose and `http://localhost:8000` in local dev (use an environment variable such as `API_ORIGIN`).
  - `frontend/.gitignore` (`node_modules`, `.next`, coverage) and `frontend/Dockerfile` (node:24-slim, production build, port 3000).
  - Scripts: `dev`, `build`, `start`, `lint`, `typecheck` (`tsc --noEmit`), `test` (`vitest --run`).
  - Ask the backend owner to uncomment the `web` service in the root Compose file.
  - Disable Next.js telemetry (`NEXT_TELEMETRY_DISABLED=1`) and use local fonts or system fonts so the build works offline (see `mmss-nextjs-app`).
- **Tests:** Vitest setup; a render test for the navigation.
- **Demo:** `docker compose up` shows the dark shell at `localhost:3000`.
- **Needs from backend:** nothing.

### Task F2: API layer, mocks, shared display components

- **Objective:** typed, validated data access that works with mocks or the real API.
- **Guidance:**
  - `npm run gen:api` runs openapi-typescript on `../contracts/openapi.json` and writes `lib/api/schema.ts`.
  - Commit the generated `lib/api/schema.ts`. The Docker build context is `frontend/` only and cannot see `../contracts`.
  - Typed fetch client that parses `application/problem+json` into an `ApiError` with `type`, `status`, `detail`.
  - Zod schemas for every response the UI uses.
  - TanStack Query provider and query hooks per resource.
  - MSW handlers that simulate a run: progress advances, events arrive in batches, the incident moves `open` to `pending_analysis` to `analyzing` to `awaiting_human_review`. Enabled with `NEXT_PUBLIC_API_MOCKS=true`. Base fixtures on the warehouse demo.
  - Components: `ProvenanceBadge` (Observed, AI interpretation, AI interpretation (template), Human decision), `PriorityBadge` (with the disclaimer "Priority reflects configured site rules. It does not indicate intent."), `StatusBadge`, `TimeDisplay` (`mm:ss.s`, `h:mm:ss.s` for long videos).
- **Tests:** Zod rejects malformed data; `ApiError` mapping; badge rendering; time formatting.
- **Demo:** the Overview page shows mocked stats through the full data path.
- **Needs from backend:** B3 (stub; contract only).

### Task F3: Sessions list, create, delete, Overview

- **Objective:** the first real screens.
- **Guidance:**
  - `/simulations`: table with name, camera, status, created time, incident counts. Delete with a confirmation dialog.
  - `/simulations/new`: form validated with Zod using the contract rules (name 1 to 120, camera ID pattern, location up to 200).
  - `/` Overview: totals, recent activity, active runs from `/api/stats`.
- **Tests:** form validation; delete confirmation flow.
- **Demo:** create, list, and delete sessions against the real backend.
- **Needs from backend:** B4 (real).

### Task F4: Workspace, upload, and video player

- **Objective:** the workspace layout with upload and playback.
- **Guidance:**
  - `/simulations/[sessionId]` with the layout in [ARCHITECTURE.md](../technical/ARCHITECTURE.md) section 10.2.
  - Upload with a progress bar and a clear message for each problem type (`video-too-large`, `video-unsupported-type`, `video-invalid`, `video-too-long`, `video-already-uploaded`).
  - Show "Videos are stored locally on this machine in the MMSS data volume and are never uploaded elsewhere." Also show the LLM-sharing note from [SAFETY_AND_PRIVACY.md](../quality/SAFETY_AND_PRIVACY.md) section 5.4.
  - Metadata panel. `VideoPlayer` uses `/api/sessions/{id}/video` with play, pause, and seek.
  - Test the proxy early: upload a file of at least 100 MB through `localhost:3000` and compare sizes, and confirm seeking sends `Range` requests that get `206`. Next.js documents a 10 MB default for buffered proxy bodies, and I could not confirm it applies to plain rewrites. If uploads are cut off, raise `experimental.proxyClientMaxBodySize`, or upload directly to the API origin and ask the backend owner to enable CORS for `http://localhost:3000` (see `mmss-nextjs-app`).
- **Tests:** upload error states; metadata rendering.
- **Demo:** upload the demo clip and seek through it.
- **Needs from backend:** B5 (real).

### Task F5: Zone editor and presets

- **Objective:** draw or load the restricted zone.
- **Guidance:**
  - `ZoneEditor` on a paused frame or `preview-frame`: click to add points, drag to move, remove a point, close the polygon, 3 to 32 points.
  - `lib/geometry.ts`: letterbox-aware conversion between video pixels, display pixels, and normalized coordinates.
  - `ZoneRulesPanel`: alert on entry, dwell threshold (1 to 3600 s, or off).
  - Preset picker from `/api/scenarios`.
  - Save with `PUT /zones`; show `zone-invalid` errors inline.
- **Tests:** fast-check P-9 round-trip; unit tests for adding, moving, and removing points.
- **Demo:** draw a zone on the demo frame, save, reload, and the zone is still there.
- **Needs from backend:** B6 (real).

### Task F6: Analysis controls, progress, live event timeline

- **Objective:** start or cancel a run and watch events arrive.
- **Guidance:**
  - `AnalysisControls`: sampling fps (0.5 to source fps) and confidence threshold (0.05 to 0.95), start, cancel, progress bar. Show `run-active` and `session-not-ready` errors.
  - Poll `/status` every second while the run is `queued`, `processing`, or `investigating`. Stop otherwise.
  - `EventTimeline` polls `/events?after_sequence=` and merges by `sequence` without duplicates.
  - Click an event to seek the video. Filters by type, track, and zone.
- **Tests:** merge never duplicates and keeps order; polling stops when the run finishes.
- **Demo:** events appear live during a run.
- **Needs from backend:** B7 for progress, B10 for events (real).

### Task F7: Detection overlay

- **Objective:** boxes and track IDs synchronized with playback.
- **Guidance:**
  - `DetectionOverlay` canvas over the player. Load detection windows (60 s or less) around the playhead and prefetch the next one.
  - Binary-search frame lookup with the stale cutoff of `1.5 / sampling_fps` ([ARCHITECTURE.md](../technical/ARCHITECTURE.md) section 10.3).
  - `requestVideoFrameCallback` with a `requestAnimationFrame` fallback.
  - Draw the zone polygon. Overlay can be toggled.
  - Labels say "#17", never words such as "suspect".
- **Tests:** frame lookup and the stale cutoff; scaling with letterboxing.
- **Demo:** boxes follow both people in the demo clip.
- **Needs from backend:** B9 (real).

### Task F8: Incident strip and Incident Center

- **Objective:** incidents are visible and easy to sort.
- **Guidance:**
  - `IncidentStrip` in the workspace: status, priority, agent progress while analyzing.
  - `/incidents`: filters for status, priority, and session. Keep the server's ordering. Show title, review priority, video time, camera, status, and the short explanation.
  - Use the label "Review priority", never "risk", "threat", or "severity".
- **Tests:** filters map to the right query parameters; badges render.
- **Demo:** the demo incident appears and its status changes.
- **Needs from backend:** B11 (real).

### Task F9: Investigation view and report

- **Objective:** the main screen for explaining an incident.
- **Guidance:** `/incidents/[incidentId]` shows:
  - Summary with its provenance label.
  - Timeline; clicking an entry seeks a mini player (or links to the workspace at that time).
  - Annotated evidence frame gallery (`/frames/{n}?annotated=true&track_id=`).
  - Event records, and rules triggered with threshold and measured values.
  - One card per agent: observations labeled Observed, interpretations labeled AI interpretation, and the `generation.method` shown.
  - Uncertainties, the limitations text, and the priority disclaimer.
  - Markdown download (`/report?format=markdown`).
  - `analysis_incomplete` shows partial findings and the error.
- **Tests:** provenance rendering for each generation method; the incomplete state.
- **Demo:** the full demo incident explained on one screen.
- **Needs from backend:** B12 (real).

### Task F10: Review controls

- **Objective:** record human decisions.
- **Guidance:**
  - Acknowledge, Dismiss (reason required), Annotate (note required, up to 2000 characters).
  - Reviewer name stored in `localStorage`.
  - Buttons disabled for `open`, `pending_analysis`, and `analyzing`.
  - History shown with the Human decision label.
- **Tests:** validation rules; disabled states; history order.
- **Demo:** acknowledge the demo incident with a note.
- **Needs from backend:** B13 (real).

### Task F11: Run selector, Event Timeline page, Settings

- **Objective:** re-runs and the remaining pages.
- **Guidance:**
  - Run selector in `SessionHeader`. A "Re-run with current settings" button. Each run shows its config snapshot.
  - `/timeline`: events across sessions. Cut this first if behind schedule.
  - `/settings`: read-only view of `/api/system`.
- **Tests:** switching runs reloads detections, events, and incidents.
- **Demo:** re-run with a 60 s threshold shows no incident; switching back shows the earlier incident.
- **Needs from backend:** B12, B13 (real).

### Task F12: Polish, end-to-end test, docs, demo

- **Objective:** ready to submit.
- **Guidance:**
  - Empty, loading, and error states on every screen. Keyboard focus. Check WCAG AA text contrast.
  - Playwright end-to-end test of the [DEMO_SCENARIOS.md](../product/DEMO_SCENARIOS.md) walkthrough with `LLM_ENABLED=false`.
  - Root `README.md`: overview, setup, testing, data storage and deletion, limitations ([SAFETY_AND_PRIVACY.md](../quality/SAFETY_AND_PRIVACY.md) section 8), model and video licenses.
  - `documentation/KIRO_WRITEUP.md`: specs, steering, and hooks actually used, with examples from both people.
  - Update the walkthrough in DEMO_SCENARIOS. Record the 3-minute video by Dec 2. Submit on Devpost by Dec 3.
- **Tests:** the Playwright test passes 10 times in a row.
- **Demo:** the full walkthrough, recorded.
- **Needs from backend:** B15 (real).
