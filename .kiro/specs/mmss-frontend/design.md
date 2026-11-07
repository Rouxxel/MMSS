# Design: MMSS Frontend

## Overview

A Next.js App Router application in TypeScript strict mode, styled with Tailwind and shadcn/ui. It talks to the backend only through `/api/*`, which Next.js rewrites to the `api` service. All server state goes through TanStack Query. Types come from `contracts/openapi.json`.

References (not repeated here):

- UI architecture: #[[file:documentation/technical/ARCHITECTURE.md]] section 10
- API behavior: #[[file:documentation/technical/API.md]]
- Contracts: #[[file:documentation/technical/DATA_CONTRACTS.md]]
- UI safety rules: #[[file:documentation/quality/SAFETY_AND_PRIVACY.md]]
- Demo walkthrough: #[[file:documentation/product/DEMO_SCENARIOS.md]]
- Plan: #[[file:documentation/plans/IMPLEMENTATION_PLAN_FRONTEND.md]]

## Layout

```text
frontend/
  app/
    layout.tsx  page.tsx (Overview)
    simulations/page.tsx  simulations/new/page.tsx  simulations/[sessionId]/page.tsx
    incidents/page.tsx  incidents/[incidentId]/page.tsx
    timeline/page.tsx  settings/page.tsx
  components/ui/        shadcn
  components/           ProvenanceBadge PriorityBadge StatusBadge TimeDisplay AppNav
  features/
    overview/ sessions/ workspace/ incidents/ investigation/ timeline/ settings/
  lib/api/              schema.ts (generated), client.ts, zod.ts, queries/
  lib/geometry.ts       coordinate transforms
  mocks/                handlers.ts, fixtures/, simulated-run.ts
  e2e/                  demo-walkthrough.spec.ts
```

## Data layer

```mermaid
flowchart LR
    C[Component] --> Q[TanStack Query hook]
    Q --> CL[client.ts typed fetch]
    CL -->|/api/*| P[Next.js rewrite]
    P --> API[FastAPI]
    CL --> Z[Zod parse]
    Z -->|ok| Q
    Z -->|fail| E[ApiError: invalid_response]
    API -->|problem+json| E2[ApiError: type, status, detail]
```

- `npm run gen:api` generates `lib/api/schema.ts` with openapi-typescript.
- `client.ts` sets JSON headers, parses `problem+json` into `ApiError`, and runs the Zod schema for each endpoint.
- MSW is enabled with `NEXT_PUBLIC_API_MOCKS=true`. `simulated-run.ts` advances progress, releases events in batches, and moves the incident through its statuses on a timer.

## Polling

| Query | Interval | Stops when |
| --- | --- | --- |
| `/status` | 1 s | Run status is not `queued`, `processing`, or `investigating` |
| `/events?after_sequence=` | 1 s | Same as above, after one final fetch |
| `/incidents` (workspace) | 2 s | No incident is `open`, `pending_analysis`, or `analyzing` |
| `/incidents/{id}` | 2 s | Incident is not `open`, `pending_analysis`, or `analyzing` |

Event merge: keep a map by `sequence`, append only sequences above the last seen, sort by sequence.

## Workspace

```text
SimulationWorkspace
  SessionHeader     name, camera, location, run selector, status, delete
  VideoStage
    VideoPlayer     <video src=/api/sessions/{id}/video>
    DetectionOverlay <canvas>
    ZoneEditor      active only when paused and editing
  AnalysisControls  sampling fps, confidence, start, cancel, progress
  ZoneRulesPanel    alert on entry, dwell threshold, preset picker
  EventTimeline     live list, filters, click to seek
  IncidentStrip     incidents for the selected run
```

## Coordinate transforms (`lib/geometry.ts`)

- `fitContain(videoW, videoH, boxW, boxH)` returns scale and offsets for `object-fit: contain`.
- `videoToDisplay`, `displayToVideo`, `normalizedToVideo`, `videoToNormalized`.
- fast-check property P-9: round trips stay within 1e-9 for any resolution and container size.

## Overlay algorithm

1. Keep a sorted array of sampled frames for the loaded window(s).
2. On each frame callback (`requestVideoFrameCallback`, else `requestAnimationFrame`), binary-search the latest frame with `timestamp <= currentTime`.
3. If `currentTime - frame.timestamp > 1.5 / sampling_fps`, clear the canvas.
4. Otherwise draw boxes and "#<track_id>" labels, scaled with `videoToDisplay`, plus the zone polygon.
5. When the playhead nears the end of the loaded window, fetch the next 30 to 60 s window.

## Provenance mapping

| Source | Label |
| --- | --- |
| Events, timestamps, rules triggered, measured values, evidence frames, timeline entries, `observations` | Observed |
| `interpretations` and summaries with `generation.method = llm` | AI interpretation |
| Same, with `generation.method = template_fallback` or `deterministic` narrative text | AI interpretation (template) |
| Reviews | Human decision |

`ProvenanceBadge` renders each label with a distinct style and text.

## Review controls

Acknowledge, Dismiss (reason select plus optional note), Annotate (note required). Reviewer name from `localStorage`, prompted once. Buttons disabled for non-reviewable statuses. After a successful review, invalidate the incident and incident list queries.

## Testing approach

- Vitest and React Testing Library for components and hooks.
- fast-check for `lib/geometry.ts` and the overlay frame lookup.
- MSW in tests for API-dependent components.
- Playwright `e2e/demo-walkthrough.spec.ts` against the full Compose stack with `LLM_ENABLED=false`.
- The `frontend-checks` hook runs `npm run lint` and `npm run typecheck` on save.


## Design additions in version 0.2

References: #[[file:documentation/technical/DETECTION_PIPELINE.md]], #[[file:documentation/technical/LIVE_SOURCES.md]], #[[file:documentation/quality/PRIVACY_REDACTION.md]].

### New routes and components

```text
app/alerts/page.tsx        Alerts list
app/sources/page.tsx       Camera sources
app/login/page.tsx         Access token gate (only when required)
features/alerts/           AlertBanner (mounted in app/layout.tsx), AlertList, AckDialog, useAlerts, useSound
features/classes/          ClassLegend, label table, candidate details
features/verification/     VerificationCard
features/sources/          SourceForm (authorization checkbox), SourceList, TestPreview
features/live/             LiveImage, LiveControls, LiveStatus, LiveNotices
lib/api/auth.ts            useAuth, 401 handling
```

### Polling additions

| Query | Interval | Stops when |
| --- | --- | --- |
| `/alerts?status=active` (global, in layout) | 2 s | Never while the tab is visible |
| `/sessions/{id}/live/frame` | sampling interval | Run not active or tab hidden |
| `/sessions/{id}/live/status` | 1 s | Run not active |
| `/sources` | 5 s on the Sources page | Page closed |

### Live view

Live mode does not use the canvas overlay. The server draws boxes, labels, and zones on the redacted frame. The client shows the image from `/live/frame` and updates it on each poll. Use an `<img>` with a cache-busting query parameter or object URLs from fetched blobs. Revoke object URLs to avoid leaks. Show frame age from the `X-Captured-At` header.

### Alert banner

- Mounted once in the root layout so it shows on every route.
- Shows the level text ("Urgent" or "Notice") and the message exactly as returned.
- `role="status"` with `aria-live="polite"` for notices and `aria-live="assertive"` for urgent alerts. Do not re-announce on each poll; announce when a new alert ID appears.
- Sound: off until the operator presses "Enable sound" (browsers block autoplay). Remember the choice in `localStorage`. Use a short bundled audio file, no remote assets.
- Acknowledge opens a dialog for reviewer name and optional note.

### Candidate display

- Group labels come from one file (`features/classes/labels.ts`): "Possible firearm-like object", "Possible bladed object", "Possible blunt object", "Flame-like region", "Smoke-like region", "Hazard label: <class>".
- Each class has a color and a text label. Toggles live in component state.
- Candidate rows show detector, confidence, confirming frames, "attached to: <host>", and "overlaps the box of track #N".

### Sources and login

- The source form disables Create until the authorization checkbox is ticked. The URL input is `type="password"`.
- Never render a full URL. Show `url_masked` and `has_credentials`.
- On 401 from any request, clear client state and redirect to `/login`.
- The login page posts the token once and relies on the HTTP-only cookie. Do not store the token in `localStorage`.

### Tests added

- Banner persists across routes. Acknowledgment shows a Human decision and leaves the incident status alone.
- Legend toggles, unavailable detector state, label table, copy lint including the new prohibited terms.
- Source form authorization rule, masked URLs, 401 redirect, hidden-tab polling pause, live frame error states.
