# Requirements: MMSS Backend

## Introduction

This spec covers the MMSS backend: the FastAPI API, the worker, the video pipeline, events, incidents, runtime agents, reports, and human review. It starts from the existing template in `backend/` with the hybrid layout described in `documentation/plans/IMPLEMENTATION_PLAN_BACKEND.md`.

Source of truth for scope: #[[file:documentation/product/PRD.md]]. Requirement IDs in brackets (for example [FR-SES-1]) refer to the PRD. Contracts: #[[file:documentation/technical/DATA_CONTRACTS.md]]. Endpoints: #[[file:documentation/technical/API.md]].

## Requirements

### Requirement 1: Simulation sessions

**User story:** As a scenario author, I want to create, list, open, and delete simulation sessions, so that I can organize analyses and remove their data.

#### Acceptance criteria

1. WHEN a client sends a valid `POST /api/sessions` THE SYSTEM SHALL create a session with a prefixed ULID and status `created`, and return 201. [FR-SES-1]
2. WHEN a session name is empty or longer than 120 characters, or the camera ID does not match `[A-Za-z0-9_-]{1,40}`, THE SYSTEM SHALL return 422 with type `validation`. [FR-SES-1]
3. WHEN a client requests `GET /api/sessions` THE SYSTEM SHALL return sessions with status, creation time, incident count, and awaiting-review count, paginated by `limit` and `cursor`. [FR-SES-2]
4. WHEN a client requests `GET /api/sessions/{id}` THE SYSTEM SHALL return the session, its video metadata, zones, and latest run. [FR-SES-3]
5. WHEN a client sends `DELETE /api/sessions/{id}` THE SYSTEM SHALL cancel any active run, delete all related rows, delete `sessions/{id}/` from the data volume, and return 204. [FR-SES-4]
6. WHEN an analysis run is created THE SYSTEM SHALL store a frozen snapshot of all configuration used by that run. [FR-SES-5]

### Requirement 2: Video ingestion

**User story:** As a scenario author, I want to upload an MP4 and have it validated, so that analysis only runs on usable video.

#### Acceptance criteria

1. WHEN a client uploads a file to `POST /api/sessions/{id}/video` THE SYSTEM SHALL stream it to disk in 1 MB chunks. [FR-VID-1]
2. IF the file exceeds `MAX_UPLOAD_MB` THEN THE SYSTEM SHALL stop reading and return 413 `video-too-large`. [FR-VID-2]
3. IF the extension or MIME type is not `.mp4` / `video/mp4` THEN THE SYSTEM SHALL return 415 `video-unsupported-type`. [FR-VID-2]
4. IF OpenCV cannot read the first frame, or fps, frame count, width, or height is not positive, THEN THE SYSTEM SHALL return 422 `video-invalid` and leave the session usable. [FR-VID-3, FR-VID-4]
5. IF the duration exceeds `MAX_VIDEO_SECONDS` THEN THE SYSTEM SHALL return 422 `video-too-long`. [FR-VID-2]
6. IF the session already has a video THEN THE SYSTEM SHALL return 409 `video-already-uploaded`.
7. WHEN an upload succeeds THE SYSTEM SHALL store duration, frame count, fps, resolution, codec, and timestamp source, and set session status `video_uploaded`. [FR-VID-5]
8. WHEN a client requests `GET /api/sessions/{id}/video` with a `Range` header THE SYSTEM SHALL return 206 with the requested bytes. [FR-VID-6]
9. WHEN a client requests `GET /api/sessions/{id}/preview-frame?t=` THE SYSTEM SHALL return a JPEG of the nearest frame, at most 1280 px wide.

### Requirement 3: Frame sampling, detection, and tracking

**User story:** As an operator, I want people detected and anonymously tracked, so that events can be derived from their movement.

#### Acceptance criteria

1. WHEN a run processes a video THE SYSTEM SHALL sample every `round(source_fps / sampling_fps)`-th frame, with a step of at least 1, always including frame 0. [FR-DET-1]
2. THE SYSTEM SHALL store each sampled frame's frame number and original video timestamp. [FR-DET-2]
3. WHEN a sampled frame is analyzed THE SYSTEM SHALL detect the `person` class and drop detections below the run's confidence threshold (default 0.40). [FR-DET-3]
4. THE SYSTEM SHALL assign integer track IDs that are unique within a run, using a tracker without appearance features. [FR-DET-4, FR-DET-5]
5. THE SYSTEM SHALL NOT store appearance embeddings, faces, or any identity data. [FR-DET-5]
6. WHEN a client requests `GET /api/sessions/{id}/detections` with a window of 60 s or less THE SYSTEM SHALL return detections grouped by frame, including frames with no detections. [FR-DET-6]
7. IF the window is longer than 60 s THEN THE SYSTEM SHALL return 422 `validation`.

### Requirement 4: Zones and rules

**User story:** As a scenario author, I want to configure a restricted zone and its rules, so that MMSS knows what to watch for.

#### Acceptance criteria

1. WHEN a client sends `PUT /api/sessions/{id}/zones` with a valid polygon THE SYSTEM SHALL replace the zones and store coordinates normalized to `[0.0, 1.0]`. [FR-ZON-1, FR-ZON-2]
2. IF a polygon has fewer than 3 or more than 32 points, is self-intersecting, has area of 0.0005 or less, or has coordinates outside `[0.0, 1.0]`, THEN THE SYSTEM SHALL return 422 `zone-invalid`. [FR-ZON-3]
3. THE SYSTEM SHALL store per-zone rules: `alert_on_entry` and `dwell_threshold_seconds` (null or 1 to 3600). [FR-ZON-4]
4. WHEN a client requests `GET /api/scenarios` THE SYSTEM SHALL return presets from `scenarios/*.json`. [FR-ZON-5]
5. WHILE the MVP is in scope THE SYSTEM SHALL accept exactly one zone per session.
6. WHEN a session has a video and at least one zone THE SYSTEM SHALL set its status to `ready`.

### Requirement 5: Events

**User story:** As an operator, I want structured, timestamped events, so that I can follow what happened over time.

#### Acceptance criteria

1. THE SYSTEM SHALL emit `track_started`, `track_ended`, `zone_entry`, `zone_exit`, and `zone_dwell_threshold_exceeded` events with run ID, sequence, video timestamp, frame number, track ID, object class, confidence, and zone ID for zone events. [FR-EVT-1, FR-EVT-2]
2. WHEN a track's anchor point changes zone membership THE SYSTEM SHALL require `entry_confirm_frames` or `exit_confirm_frames` consecutive sampled frames (default 2) before emitting the change. [FR-EVT-3]
3. THE SYSTEM SHALL emit at most one dwell event per stay, at the first sampled frame where dwell is at least the threshold. [FR-EVT-4]
4. WHEN a track is lost or the video ends while inside a zone THE SYSTEM SHALL emit `zone_exit` with reason `track_lost` or `video_end`.
5. THE SYSTEM SHALL number events `1..N` per run in order of `(timestamp, event type order, track_id, zone_id)`. [INV-2]
6. WHEN a client requests `GET /api/sessions/{id}/events?after_sequence=N` THE SYSTEM SHALL return only events with sequence greater than N, filtered by optional type, track, and zone. [FR-EVT-5, FR-EVT-6]

### Requirement 6: Analysis runs and jobs

**User story:** As a scenario author, I want to start, cancel, and re-run analyses without blocking the UI.

#### Acceptance criteria

1. WHEN a client sends `POST /api/sessions/{id}/analyze` for a ready session with no active run THE SYSTEM SHALL create a run, enqueue an `analyze_run` job, and return 202. [FR-RUN-1]
2. IF a run is already active THEN THE SYSTEM SHALL return 409 `run-active`. IF the session is not ready THEN THE SYSTEM SHALL return 409 `session-not-ready`. [FR-RUN-1]
3. WHEN a client sends `POST /api/runs/{id}/cancel` for an active run THE SYSTEM SHALL stop within one sampled frame, keep events produced so far, close open incidents, and mark the run `cancelled`. [FR-RUN-2]
4. WHEN a new run starts THE SYSTEM SHALL keep earlier runs. [FR-RUN-3]
5. THE SYSTEM SHALL run analysis and agent work in a separate worker process. [NFR-3]
6. IF a running job's heartbeat is older than 60 s THEN THE SYSTEM SHALL mark the job and its run `failed` with an error. [NFR-5]
7. WHEN a client requests `GET /api/sessions/{id}/status` THE SYSTEM SHALL return status, progress, current video time, counts, and error.

### Requirement 7: Incidents

**User story:** As an operator, I want candidate incidents created only when configured rules fire.

#### Acceptance criteria

1. WHEN a dwell event is emitted for a zone with a dwell threshold THE SYSTEM SHALL open a `prolonged_presence` incident. [FR-INC-1]
2. WHEN a zone entry is emitted for a zone with `alert_on_entry = true` THE SYSTEM SHALL open a `restricted_entry` incident. [FR-INC-1]
3. THE SYSTEM SHALL create at most one incident per `(run_id, rule_id, zone_id, track_id, entry_event_id)`, upgrading `restricted_entry` to `prolonged_presence` for the same stay. [FR-INC-2, INV-7]
4. WHEN the matching exit is emitted THE SYSTEM SHALL set the incident to `pending_analysis` and enqueue `investigate_incident`. [FR-INC-3]
5. WHEN a client requests `GET /api/incidents` THE SYSTEM SHALL return incidents ordered by reviewable status, then priority, then creation time, with optional filters. [FR-DSH-3]

### Requirement 8: Agent workflow

**User story:** As an operator, I want each incident analyzed by specialist agents with grounded, explainable output.

#### Acceptance criteria

1. WHEN an `investigate_incident` job runs THE SYSTEM SHALL run Vision Analysis, Behavior Analysis, Safety and Risk Assessment, and Incident Investigator in that order. [FR-INC-4]
2. THE SYSTEM SHALL compute review priority with policy `policy-v1` (P-1 high, P-2 medium, P-3 low) and never from LLM output. [FR-INC-5]
3. THE SYSTEM SHALL validate every agent output against its schema and against `allowed_references`. [FR-INC-6]
4. IF LLM output fails validation twice, times out, or errors, THEN THE SYSTEM SHALL use template text and record `generation.method = template_fallback`. [FR-INC-6]
5. IF any agent fails THEN THE SYSTEM SHALL store the partial findings and set status `analysis_incomplete`. [FR-INC-7]
6. WHEN all agents complete THE SYSTEM SHALL set status `awaiting_human_review`.
7. THE SYSTEM SHALL NOT include images, base64 data, or file paths in any agent context. [NFR-7, PROH-8]
8. THE SYSTEM SHALL reject LLM text containing prohibited terms or ungrounded track IDs, event IDs, times, or frame numbers.
9. WHEN `LLM_ENABLED=false` THE SYSTEM SHALL complete the workflow with templates only. [NFR-10]

### Requirement 9: Evidence and reports

**User story:** As an operator, I want evidence frames and a structured report for each incident.

#### Acceptance criteria

1. THE SYSTEM SHALL select up to 6 evidence frames, including the entry frame, the dwell frame (if any), and the exit or last-seen frame. [FR-INV-2]
2. WHEN a client requests `GET /api/runs/{id}/frames/{n}?annotated=true&track_id=` THE SYSTEM SHALL return the frame with the track's box and the zone drawn, and cache it. [FR-INV-2]
3. IF the frame was not sampled in that run THEN THE SYSTEM SHALL return 404.
4. WHEN the investigator completes THE SYSTEM SHALL store a report with timeline, rules triggered, evidence, findings, uncertainties, and the fixed limitations text. [FR-INV-4, FR-INV-5]
5. WHEN a client requests `GET /api/incidents/{id}/report?format=markdown` THE SYSTEM SHALL return `text/markdown` as an attachment. [FR-INV-6]
6. THE SYSTEM SHALL build timeline descriptions from fixed templates only.

### Requirement 10: Human review

**User story:** As an operator, I want to acknowledge, dismiss, or annotate incidents, with a permanent record.

#### Acceptance criteria

1. WHEN a client sends a valid `POST /api/incidents/{id}/review` THE SYSTEM SHALL append a review with action, reason, note, reviewer name, and time. [FR-REV-1, FR-REV-3]
2. IF the action is `dismiss` without a `dismiss_reason`, or `annotate` without a note, THEN THE SYSTEM SHALL return 422. [FR-REV-2]
3. IF the incident is `open`, `pending_analysis`, or `analyzing` THEN THE SYSTEM SHALL return 409 `incident-not-reviewable`.
4. THE SYSTEM SHALL apply the status transitions in ARCHITECTURE section 7.1. Annotations do not change status.
5. THE SYSTEM SHALL NOT edit or delete reviews except when the session is deleted.

### Requirement 11: Errors, security, and operations

**User story:** As a developer, I want consistent errors, safe defaults, and observable behavior.

#### Acceptance criteria

1. THE SYSTEM SHALL return all errors as RFC 9457 `application/problem+json` with the types in API.md section 3.
2. THE SYSTEM SHALL bind `api` to `127.0.0.1` in the default Compose setup. [NFR-8]
3. THE SYSTEM SHALL read secrets from environment variables only and never return or log them. [NFR-8]
4. THE SYSTEM SHALL build file paths only from server-generated IDs and confine access to `DATA_DIR`.
5. THE SYSTEM SHALL allow 600 requests per minute on polling endpoints and 10 per minute on upload.
6. WHEN `docker compose up` runs THE SYSTEM SHALL start `db`, `api`, and `worker` without a GPU. [NFR-9]
7. THE SYSTEM SHALL write structured logs including `session_id`, `run_id`, and `incident_id` where relevant. [NFR-12]

### Requirement 12: Performance and repeatability

#### Acceptance criteria

1. THE SYSTEM SHALL process a 2-minute 1080p clip at 5 fps sampling in 4 minutes or less on the demo laptop CPU, or the target SHALL be adjusted after the B8 spike. [NFR-1]
2. THE SYSTEM SHALL complete one incident's agent workflow in 2 s or less with the LLM off and 30 s or less with it on. [NFR-2]
3. WHILE analysis runs THE SYSTEM SHALL answer non-upload API requests in 500 ms or less. [NFR-3]
4. WHEN a run repeats with identical video, config, weights, and hardware THE SYSTEM SHALL produce identical detections, events, incidents, and priorities. [NFR-4, INV-11]
5. THE SYSTEM SHALL validate all data crossing component boundaries with Pydantic. [NFR-6]
