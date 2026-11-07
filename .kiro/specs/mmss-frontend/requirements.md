# Requirements: MMSS Frontend

## Introduction

This spec covers the MMSS web UI: the dashboard, the simulation workspace, the Incident Center, the investigation view, and human review controls. It is built with Next.js against the API contract in `contracts/openapi.json`. The plan is `documentation/plans/IMPLEMENTATION_PLAN_FRONTEND.md`.

Source of truth for scope: #[[file:documentation/product/PRD.md]]. Requirement IDs in brackets refer to the PRD. UI architecture: #[[file:documentation/technical/ARCHITECTURE.md]] section 10. Safety rules for UI copy: #[[file:documentation/quality/SAFETY_AND_PRIVACY.md]].

## Requirements

### Requirement 1: Application shell and visual design

**User story:** As an operator, I want a clear, dark, video-first interface, so that I can focus on footage and incidents.

#### Acceptance criteria

1. THE UI SHALL show navigation to Overview, Simulations, Incident Center, Event Timeline, and Settings. [FR-DSH-1]
2. THE UI SHALL use a dark theme following blueprint section 9.5, with restrained warning colors and readable timelines. [FR-DSH-5]
3. THE UI SHALL show every status and priority with a text label as well as a color. [NFR-11]
4. THE UI SHALL meet WCAG 2.1 AA contrast for text. [NFR-11]
5. THE UI SHALL NOT load analytics, telemetry, or third-party scripts.

### Requirement 2: API access

**User story:** As a developer, I want typed, validated API access, so that UI bugs from bad data are caught at the boundary.

#### Acceptance criteria

1. THE UI SHALL use TypeScript types generated from `contracts/openapi.json` only. [NFR-6]
2. WHEN an API response arrives THE UI SHALL validate it with Zod, and IF validation fails THEN THE UI SHALL show an error state. [NFR-6]
3. WHEN the API returns `application/problem+json` THE UI SHALL map it to an error with `type`, `status`, and `detail`, and show a message specific to the `type`.
4. WHEN `NEXT_PUBLIC_API_MOCKS=true` THE UI SHALL serve all API calls from MSW mocks that simulate a full run.
5. THE UI SHALL call the backend through the same-origin `/api/*` proxy.

### Requirement 3: Overview and sessions

**User story:** As a scenario author, I want to see totals and manage sessions.

#### Acceptance criteria

1. THE Overview SHALL show totals for sessions, videos processed, events, incidents awaiting review, recent activity, and active runs. [FR-DSH-2]
2. THE Simulations page SHALL list sessions with name, camera, status, creation time, and incident counts. [FR-SES-2]
3. WHEN the user submits the create form with invalid values THE UI SHALL show field errors before calling the API. [FR-SES-1]
4. WHEN the user chooses delete THE UI SHALL ask for confirmation, then call `DELETE /api/sessions/{id}` and remove the row. [FR-SES-4]

### Requirement 4: Upload and playback

**User story:** As a scenario author, I want to upload a video and play it back.

#### Acceptance criteria

1. WHEN the user uploads a file THE UI SHALL show upload progress.
2. IF the upload fails THEN THE UI SHALL show a message for `video-too-large`, `video-unsupported-type`, `video-invalid`, `video-too-long`, or `video-already-uploaded`. [FR-VID-4]
3. THE upload screen SHALL state that videos are stored locally and never uploaded elsewhere, and that session, camera, location, and zone names may be sent to the configured LLM provider when the LLM is enabled.
4. THE workspace SHALL show the video metadata. [FR-VID-5]
5. THE video player SHALL support play, pause, and seek. [FR-VID-6]

### Requirement 5: Zone editor

**User story:** As a scenario author, I want to draw a restricted zone on the video.

#### Acceptance criteria

1. WHEN the video is paused THE UI SHALL let the user add, move, and remove polygon points, with 3 to 32 points. [FR-ZON-1]
2. THE UI SHALL convert between display pixels and normalized coordinates, accounting for letterboxing. [FR-ZON-2]
3. THE UI SHALL let the user set "alert on entry" and the dwell threshold (off, or 1 to 3600 s). [FR-ZON-4]
4. THE UI SHALL let the user apply a preset from `/api/scenarios`. [FR-ZON-5]
5. IF the API returns `zone-invalid` THEN THE UI SHALL show the error next to the editor. [FR-ZON-3]

### Requirement 6: Analysis control and live events

**User story:** As a scenario author, I want to start an analysis and watch events appear.

#### Acceptance criteria

1. THE UI SHALL let the user set sampling fps (0.5 to source fps) and confidence threshold (0.05 to 0.95), then start a run. [FR-RUN-1]
2. WHILE a run is `queued`, `processing`, or `investigating` THE UI SHALL poll status and events every second, and stop polling otherwise.
3. THE UI SHALL show a progress bar with percent processed.
4. THE UI SHALL let the user cancel an active run. [FR-RUN-2]
5. THE event timeline SHALL merge new events by sequence without duplicates and keep chronological order. [FR-EVT-5]
6. WHEN the user clicks an event THE UI SHALL seek the video to its timestamp. [FR-EVT-5]
7. THE event timeline SHALL filter by event type, track, and zone. [FR-EVT-6]

### Requirement 7: Detection overlay

**User story:** As an operator, I want boxes and anonymous track IDs drawn on the video.

#### Acceptance criteria

1. WHILE the video plays THE UI SHALL draw boxes and track IDs for the latest sampled frame at or before the current time. [FR-DET-6]
2. IF the latest sampled frame is older than `1.5 / sampling_fps` seconds THEN THE UI SHALL draw no boxes.
3. THE UI SHALL draw the zone polygon and let the user toggle the overlay. [FR-DET-6]
4. THE UI SHALL label tracks only as "#<id>", with no identity or judgment words.

### Requirement 8: Incidents

**User story:** As an operator, I want a prioritized incident list and live agent progress.

#### Acceptance criteria

1. THE workspace SHALL show incidents for the selected run with status, review priority, and agent progress. [FR-INC-8]
2. THE Incident Center SHALL list title, review priority, video time, camera, status, and short explanation, filterable by status, priority, and session. [FR-DSH-3]
3. THE UI SHALL label priority as "Review priority" and never as risk, threat, or severity.

### Requirement 9: Investigation view

**User story:** As an operator, I want to see all the evidence and reasoning for an incident in one place.

#### Acceptance criteria

1. THE investigation view SHALL show the summary, timeline, evidence frames, event records, rules triggered with threshold and measured values, agent findings, uncertainties, limitations, and review history. [FR-INV-1]
2. WHEN the user clicks a timeline entry or evidence frame THE UI SHALL seek the video to that time. [FR-INV-3]
3. THE UI SHALL label each content block as Observed, AI interpretation, AI interpretation (template), or Human decision, based on `generation.method` and source. [FR-REV-4]
4. THE UI SHALL show "Priority reflects configured site rules. It does not indicate intent." next to every priority.
5. THE UI SHALL let the user download the report as Markdown. [FR-INV-6]
6. WHEN the incident is `analysis_incomplete` THE UI SHALL show partial findings and the error.

### Requirement 10: Human review

**User story:** As an operator, I want to acknowledge, dismiss, or annotate incidents.

#### Acceptance criteria

1. THE UI SHALL offer Acknowledge, Dismiss, and Annotate actions. [FR-REV-1]
2. WHEN the user dismisses THE UI SHALL require a reason. WHEN the user annotates THE UI SHALL require a note of up to 2000 characters. [FR-REV-2]
3. THE UI SHALL disable review actions for `open`, `pending_analysis`, and `analyzing` incidents.
4. THE UI SHALL remember the reviewer name locally and send it with each review. [FR-REV-3]
5. THE UI SHALL show review history labeled Human decision, visually distinct from other content. [FR-REV-4]

### Requirement 11: Runs, timeline, settings

#### Acceptance criteria

1. THE workspace SHALL let the user select a run and see its configuration snapshot. [FR-SES-5]
2. THE UI SHALL let the user start a new run with the current settings, keeping earlier runs. [FR-RUN-3]
3. WHEN the user switches runs THE UI SHALL reload detections, events, and incidents for that run.
4. THE Event Timeline page SHALL list events across sessions.
5. THE Settings page SHALL show read-only system information from `/api/system`. [FR-DSH-4]

### Requirement 12: Demo readiness

#### Acceptance criteria

1. EVERY screen SHALL have empty, loading, and error states.
2. A Playwright test SHALL complete the DEMO_SCENARIOS walkthrough with `LLM_ENABLED=false`, passing 10 times in a row.
3. THE root README SHALL document setup, testing, data storage and deletion, limitations, and licenses.
