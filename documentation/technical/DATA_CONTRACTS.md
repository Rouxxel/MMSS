# MMSS Data Contracts

| Field | Value |
| --- | --- |
| Document version | 0.2 (draft) |
| Contract schema version | `1.0` |
| Last updated | 2026-11-24 |
| Related | [ARCHITECTURE.md](ARCHITECTURE.md), [API.md](API.md), [RUNTIME_AGENTS.md](RUNTIME_AGENTS.md) |

These contracts are the shared language between the pipeline, the orchestrator, the agents, the API, and the frontend. The Pydantic models in `backend/src/models/` are the source of truth. This document describes them. If the two disagree, fix whichever is wrong and update both in the same change.

---

## 1. Conventions

| Topic | Rule |
| --- | --- |
| Field names | `snake_case` in JSON and Python. The frontend uses the generated types as-is. |
| IDs | Prefixed ULIDs, for example `ses_01JC8Z...`. Prefixes: `ses` session, `vid` video, `zon` zone, `run` analysis run, `det` detection, `evt` event, `inc` incident, `fnd` agent finding, `rpt` report, `rev` review, `job` job, `src` source, `ver` verification, `alr` alert. ULIDs sort by creation time. |
| Track IDs | Integers assigned by the tracker. Unique within a run only. Never reused within a run. |
| Frame references | `{ "run_id": "...", "frame_number": 120 }`. A frame has no separate ID. |
| Time | `video_timestamp_seconds` is a float (seconds from video start, 3 decimal places). Wall-clock fields (`created_at`, etc.) are ISO 8601 UTC strings. |
| Coordinates | Bounding boxes in source video pixels (`x1, y1, x2, y2`, with `x1 < x2`, `y1 < y2`). Zone polygons normalized to `[0.0, 1.0]`. |
| Confidence | Float in `[0.0, 1.0]`. |
| Enums | Lowercase `snake_case` strings. Unknown values are rejected. |
| Versioning | Every top-level contract has `schema_version`. Additive, optional fields keep `1.x`. Removing or renaming a field, or changing its meaning, requires `2.0` and a migration. |
| Validation | Pydantic models use `extra="forbid"` on all inbound contracts and all agent outputs. |

## 2. Enumerations

| Enum | Values |
| --- | --- |
| `SessionStatus` | `created`, `video_uploaded`, `ready`, `processing`, `completed`, `failed` |
| `RunStatus` | `queued`, `processing`, `investigating`, `completed`, `completed_with_errors`, `failed`, `cancelled` |
| `ObjectGroup` | `person`, `animal`, `vehicle`, `firearm_candidate`, `bladed_candidate`, `blunt_candidate`, `fire`, `smoke`, `hazard_label`, `hazard_host` |
| `class_name` | String validated against the class registry (see [DETECTION_PIPELINE.md](DETECTION_PIPELINE.md) section 4). Faces and license plates are not part of the registry. |
| `EventType` | `track_started`, `candidate_detected`, `zone_entry`, `zone_dwell_threshold_exceeded`, `zone_exit`, `candidate_cleared`, `track_ended` |
| `ZoneExitReason` | `left_zone`, `track_lost`, `video_end` |
| `RuleId` | `restricted_entry`, `prolonged_presence`, `weapon_candidate`, `fire_or_smoke`, `hazard_label`, `animal_presence` |
| `ReviewPriority` | `low`, `medium`, `high` |
| `IncidentStatus` | `open`, `pending_analysis`, `analyzing`, `awaiting_human_review`, `analysis_incomplete`, `acknowledged`, `dismissed` |
| `AgentName` | `vision_analysis`, `visual_verification`, `behavior_analysis`, `safety_risk_assessment`, `incident_investigator` |
| `AgentStatus` | `completed`, `failed`, `skipped` |
| `GenerationMethod` | `deterministic`, `llm`, `vlm`, `template_fallback` |
| `RecommendedNextStep` | `human_review_recommended`, `human_review_optional`, `no_action_suggested` |
| `InterpretationConfidence` | `low`, `medium`, `high` |
| `ReviewAction` | `acknowledge`, `dismiss`, `annotate` |
| `DismissReason` | `authorized_activity`, `detection_error`, `tracking_error`, `not_relevant`, `other` |
| `JobType` | `analyze_run`, `live_run`, `verify_incident`, `investigate_incident`, `prepare_video` |
| `VideoStatus` | `preparing`, `ready`, `failed` |
| `JobStatus` | `queued`, `running`, `succeeded`, `failed`, `cancelled` |
| `SessionSourceType` | `file`, `live` |
| `RunMode` | `file`, `live` |
| `SourceKind` | `rtsp`, `http_mjpeg`, `file_loop` |
| `SourceStatus` | `connecting`, `online`, `degraded`, `offline` |
| `VerificationMethod` | `crop_redetect`, `vlm` |
| `VerificationVerdict` | `confirmed`, `not_confirmed`, `inconclusive`, `unavailable` |
| `AlertLevel` | `notice`, `urgent` |
| `AlertStatus` | `active`, `acknowledged`, `dismissed` |

Event type ordering for ties at the same timestamp (used when assigning `sequence`): `track_started` < `candidate_detected` < `zone_entry` < `zone_dwell_threshold_exceeded` < `zone_exit` < `candidate_cleared` < `track_ended`. Ties within the same type are broken by `track_id`, then `zone_id`. Fields added in version 0.2 (section 5) are part of the contract.

## 3. Entities

### 3.1 Session

```json
{
  "schema_version": "1.0",
  "session_id": "ses_01JC8Z4Q6V3X9T2N8K5M7R1P0A",
  "name": "Warehouse simulation",
  "camera_id": "SIM-CAM-01",
  "location": "Warehouse equipment area",
  "simulated_start_time": null,
  "source_type": "file",
  "source_id": null,
  "status": "ready",
  "latest_run_id": "run_01JC8Z9...",
  "created_at": "2026-11-10T10:00:00Z",
  "updated_at": "2026-11-10T10:04:12Z"
}
```

| Field | Type | Rules |
| --- | --- | --- |
| `name` | string | 1 to 120 characters, trimmed |
| `camera_id` | string | 1 to 40 characters, `[A-Za-z0-9_-]` |
| `location` | string | 0 to 200 characters |
| `simulated_start_time` | ISO 8601 or null | Display only. Never used in rule evaluation. |

### 3.2 Video

```json
{
  "schema_version": "1.0",
  "video_id": "vid_01JC8Z...",
  "session_id": "ses_01JC8Z...",
  "original_filename": "warehouse_sample.mp4",
  "content_type": "video/mp4",
  "size_bytes": 48211234,
  "duration_seconds": 75.04,
  "frame_count": 2251,
  "fps": 30.0,
  "width": 1920,
  "height": 1080,
  "codec": "h264",
  "timestamp_source": "container",
  "uploaded_at": "2026-11-10T10:01:00Z",
  "status": "ready",
  "preparation_error": null
}
```

`original_filename` is metadata only and is never used to build a path.

| Field | Type | Rules |
| --- | --- | --- |
| `status` | `VideoStatus` | `preparing` while the redacted transcode that replaces the original upload is built (a `prepare_video` job), `ready` once it can be analyzed and streamed, `failed` if preparation failed. Defaults to `ready`. Additive in `1.x`. |
| `preparation_error` | string or null | Fixed failure label, at most 200 characters, never exception text. Null unless `status` is `failed`. |

A video that is not `ready` cannot be analyzed or streamed: those requests return problem type `video-not-ready` (409). The full problem type list is in [API.md](API.md) section 3.

### 3.3 Zone

```json
{
  "schema_version": "1.0",
  "zone_id": "zon_01JC8Z...",
  "session_id": "ses_01JC8Z...",
  "name": "Restricted equipment area",
  "polygon": [[0.52, 0.41], [0.88, 0.40], [0.93, 0.95], [0.49, 0.97]],
  "rules": {
    "alert_on_entry": false,
    "dwell_threshold_seconds": 30.0,
    "groups": ["person"]
  }
}
```

| Field | Rules |
| --- | --- |
| `name` | 1 to 80 characters |
| `polygon` | 3 to 32 points; each coordinate in `[0.0, 1.0]`; valid simple polygon (not self-intersecting); area greater than 0.0005 |
| `rules.dwell_threshold_seconds` | null (off) or between 1 and 3600 |
| `rules.groups` | 1 or more `ObjectGroup` values the zone applies to. Default `["person"]`. |

A session holds at most 8 zones (`PUT` of the zone list).

### 3.4 Analysis run

A run is one execution of the pipeline on a session's video. It stores a frozen copy of all configuration it used.

```json
{
  "schema_version": "1.0",
  "run_id": "run_01JC8Z9...",
  "session_id": "ses_01JC8Z...",
  "mode": "file",
  "status": "processing",
  "config": {
    "sampling_fps": 5.0,
    "confidence_threshold": 0.4,
    "thresholds": { "firearm_candidate": 0.55, "bladed_candidate": 0.6, "blunt_candidate": 0.6 },
    "entry_confirm_frames": 2,
    "exit_confirm_frames": 2,
    "track_lost_timeout_seconds": 2.0,
    "confirm_k": 3,
    "confirm_m": 5,
    "clear_after_seconds": 3.0,
    "zones": [ { "zone_id": "zon_...", "name": "...", "polygon": [[0.52, 0.41]], "rules": { "alert_on_entry": false, "dwell_threshold_seconds": 30.0, "groups": ["person"] } } ],
    "detector_bank": [ { "name": "general", "model": "rfdetr-nano", "groups": ["person", "animal", "vehicle"], "every_n_frames": 1, "weights_sha256": "9f2c..." } ],
    "tracker": "bytetrack",
    "pipeline_version": "0.1.0",
    "redaction": { "face_model": "yunet", "plate_mode": "fallback", "padding": 0.25, "hold_frames": 3 },
    "verification": { "crop_redetect": true, "vlm_enabled": false, "vlm_model": null },
    "alerts": { "min_priority": "medium", "webhook_enabled": false },
    "llm_enabled": true,
    "llm_model": "example-model",
    "policy_version": "policy-v2"
  },
  "progress": {
    "frames_total": 376,
    "frames_processed": 140,
    "frames_failed": 0,
    "percent": 37.2,
    "elapsed_seconds": 41.5,
    "dropped_frames": 0
  },
  "counts": { "detections": 512, "events": 6, "incidents": 1 },
  "redaction_stats": { "frames_redacted": 140, "frames_dropped": 0, "faces_blurred": 3, "plates_blurred": 0 },
  "error": null,
  "started_at": "2026-11-10T10:02:00Z",
  "finished_at": null
}
```

`frames_total` counts sampled frames, not source frames.

### 3.5 Detection

```json
{
  "detection_id": "det_01JC8Z...",
  "run_id": "run_01JC8Z9...",
  "frame_number": 120,
  "video_timestamp_seconds": 4.0,
  "object_group": "person",
  "class_name": "person",
  "confidence": 0.94,
  "bounding_box": { "x1": 120, "y1": 80, "x2": 260, "y2": 420 },
  "track_id": 17,
  "source_detector": "general",
  "attached_to": null,
  "overlaps_track_id": null
}
```

`track_id` is null for detections the tracker did not assign. The API groups detections by frame for the overlay (see [API.md](API.md)).

### 3.6 Track

```json
{
  "run_id": "run_01JC8Z9...",
  "track_id": 17,
  "object_group": "person",
  "class_name": "person",
  "first_seen_seconds": 12.0,
  "last_seen_seconds": 62.4,
  "observed_frames": 248,
  "expected_frames": 253,
  "mean_confidence": 0.88,
  "min_confidence": 0.47
}
```

`expected_frames` is the number of sampled frames between first and last sighting. `observed_frames / expected_frames` is the track's coverage, used by the Vision Analysis Agent.

### 3.7 Event

```json
{
  "schema_version": "1.0",
  "event_id": "evt_01JC8Z...",
  "run_id": "run_01JC8Z9...",
  "session_id": "ses_01JC8Z...",
  "camera_id": "SIM-CAM-01",
  "sequence": 3,
  "event_type": "zone_entry",
  "video_timestamp_seconds": 19.0,
  "frame_number": 570,
  "track_id": 17,
  "object_type": "person",
  "zone_id": "zon_01JC8Z...",
  "confidence": 0.94,
  "attributes": {},
  "evidence_frames": [{ "run_id": "run_01JC8Z9...", "frame_number": 570 }]
}
```

`attributes` by event type:

| Event type | Attributes |
| --- | --- |
| `track_started` | none |
| `track_ended` | `reason`: `track_lost` or `video_end` |
| `zone_entry` | none |
| `zone_dwell_threshold_exceeded` | `threshold_seconds`, `dwell_seconds`, `entry_event_id` |
| `zone_exit` | `reason` (`ZoneExitReason`), `dwell_seconds`, `entry_event_id` |
| `candidate_detected`, `candidate_cleared` | See section 5.2 |

`confidence` is the detector confidence of the track's box at the event frame. For `zone_exit` with reason `track_lost` or `video_end`, it is the last observed confidence.

### 3.8 Incident

```json
{
  "schema_version": "1.0",
  "incident_id": "inc_01JC8Z...",
  "run_id": "run_01JC8Z9...",
  "session_id": "ses_01JC8Z...",
  "camera_id": "SIM-CAM-01",
  "title": "Prolonged presence in Restricted equipment area",
  "rules_triggered": [
    {
      "rule_id": "prolonged_presence",
      "zone_id": "zon_01JC8Z...",
      "zone_name": "Restricted equipment area",
      "threshold_seconds": 30.0,
      "measured_seconds": 43.0
    }
  ],
  "track_id": 17,
  "zone_id": "zon_01JC8Z...",
  "start_seconds": 19.0,
  "end_seconds": 62.0,
  "status": "awaiting_human_review",
  "review_priority": "medium",
  "event_ids": ["evt_...entry", "evt_...dwell", "evt_...exit"],
  "summary": "Anonymous track #17 entered Restricted equipment area at 00:19.0 and remained for 43.0 s, exceeding the configured 30 s threshold.",
  "summary_provenance": "llm",
  "uncertainties": [
    "The video does not establish whether the person was authorized to be in the area."
  ],
  "evidence_frames": [
    { "run_id": "run_01JC8Z9...", "frame_number": 570 },
    { "run_id": "run_01JC8Z9...", "frame_number": 1470 },
    { "run_id": "run_01JC8Z9...", "frame_number": 1860 }
  ],
  "created_at": "2026-11-10T10:03:01Z",
  "updated_at": "2026-11-10T10:03:20Z"
}
```

- `title` is generated from a fixed template per rule, never by an LLM.
- `review_priority` is set from policy `policy-v2` when the incident opens, with `priority_provisional = true`. The Safety and Risk Assessment Agent replaces it and sets `priority_provisional = false` when it completes. If that agent fails, the provisional value stays.
- `summary` is null until the Incident Investigator completes. `summary_provenance` is `llm` or `template_fallback`.

### 3.9 Agent finding (agent output contract)

Every agent returns exactly one `AgentFinding` per incident.

```json
{
  "schema_version": "1.0",
  "finding_id": "fnd_01JC8Z...",
  "incident_id": "inc_01JC8Z...",
  "agent_name": "behavior_analysis",
  "agent_version": "0.1.0",
  "status": "completed",
  "input_event_ids": ["evt_...entry", "evt_...dwell", "evt_...exit"],
  "observations": [
    {
      "text": "Track #17 entered the zone at 00:19.0 and exited at 01:02.0.",
      "event_ids": ["evt_...entry", "evt_...exit"]
    }
  ],
  "interpretations": [
    {
      "text": "The sequence matches the configured prolonged presence pattern: entry followed by continuous presence beyond the threshold.",
      "basis_event_ids": ["evt_...entry", "evt_...dwell"],
      "confidence": "high"
    }
  ],
  "uncertainties": ["Tracking coverage was 98%; a brief gap at 00:41 could hide a short exit."],
  "evidence_frames": [{ "run_id": "run_01JC8Z9...", "frame_number": 1470 }],
  "recommended_next_step": "human_review_recommended",
  "output": {},
  "generation": {
    "method": "llm",
    "model": "example-model",
    "prompt_version": "behavior-v1",
    "latency_ms": 2140,
    "fallback_reason": null
  },
  "error": null,
  "created_at": "2026-11-10T10:03:12Z"
}
```

Rules:

- `observations` restate pipeline facts. Each must cite at least one `event_id` from `input_event_ids`.
- `interpretations` are agent reasoning. Each must cite `basis_event_ids` from `input_event_ids`.
- `evidence_frames` must be frames referenced by the input events or the frame candidates passed to the agent.
- `output` holds agent-specific structured data, defined in [RUNTIME_AGENTS.md](RUNTIME_AGENTS.md) (for example, the risk agent's `review_priority` and `policy_id`).
- A finding with `status = failed` has a non-null `error` and may have empty lists.

### 3.10 Incident report

```json
{
  "schema_version": "1.0",
  "report_id": "rpt_01JC8Z...",
  "incident_id": "inc_01JC8Z...",
  "generated_at": "2026-11-10T10:03:20Z",
  "title": "Prolonged presence in Restricted equipment area",
  "session": { "name": "Warehouse simulation", "camera_id": "SIM-CAM-01", "location": "Warehouse equipment area" },
  "review_priority": "medium",
  "priority_basis": "Policy P-2: dwell exceeded threshold by less than 2x.",
  "summary": { "text": "...", "provenance": "llm" },
  "timeline": [
    { "video_timestamp_seconds": 12.0, "display_time": "00:12.0", "event_id": "evt_...", "description": "Anonymous track #17 detected (person, confidence 0.91)." },
    { "video_timestamp_seconds": 19.0, "display_time": "00:19.0", "event_id": "evt_...", "description": "Track #17 entered Restricted equipment area." },
    { "video_timestamp_seconds": 49.0, "display_time": "00:49.0", "event_id": "evt_...", "description": "Track #17 remained in the zone beyond the 30 s threshold." },
    { "video_timestamp_seconds": 62.0, "display_time": "01:02.0", "event_id": "evt_...", "description": "Track #17 left Restricted equipment area after 43.0 s." }
  ],
  "rules_triggered": [ { "rule_id": "prolonged_presence", "zone_name": "Restricted equipment area", "threshold_seconds": 30.0, "measured_seconds": 43.0 } ],
  "evidence": [
    { "run_id": "run_...", "frame_number": 570, "video_timestamp_seconds": 19.0, "caption": "Zone entry" },
    { "run_id": "run_...", "frame_number": 1470, "video_timestamp_seconds": 49.0, "caption": "Threshold exceeded" },
    { "run_id": "run_...", "frame_number": 1860, "video_timestamp_seconds": 62.0, "caption": "Zone exit" }
  ],
  "verification": null,
  "agent_findings": [ { "agent_name": "vision_analysis", "finding_id": "fnd_..." } ],
  "uncertainties": ["..."],
  "limitations": "This report describes observable events detected by automated models in prerecorded video. It does not establish identity, authorization, or intent. A human reviewer must verify the evidence before taking any action.",
  "human_review": []
}
```

- `timeline` descriptions are generated from fixed templates per event type. They are never LLM text.
- `limitations` is a fixed string.
- `human_review` is filled at read time from `reviews`.
- `verification` holds the incident's verification record (section 5.5), or null when none exists.

### 3.11 Review

```json
{
  "review_id": "rev_01JC8Z...",
  "incident_id": "inc_01JC8Z...",
  "action": "dismiss",
  "dismiss_reason": "authorized_activity",
  "note": "Maintenance staff on scheduled inspection.",
  "reviewer_name": "Demo operator",
  "created_at": "2026-11-10T10:05:00Z"
}
```

- `dismiss_reason` is required when `action = dismiss`, and must be null otherwise.
- `note` is required when `action = annotate`. Maximum 2000 characters.
- `reviewer_name` is 1 to 80 characters. There are no accounts in the MVP, so this is free text.
- Reviews are append-only. They are never edited or deleted, except when the whole session is deleted.

### 3.12 Job

```json
{
  "job_id": "job_01JC8Z...",
  "type": "analyze_run",
  "status": "running",
  "run_id": "run_01JC8Z9...",
  "incident_id": null,
  "attempts": 1,
  "cancel_requested": false,
  "locked_at": "2026-11-10T10:02:00Z",
  "heartbeat_at": "2026-11-10T10:02:35Z",
  "error": null,
  "created_at": "2026-11-10T10:01:59Z"
}
```

Jobs are internal and are not exposed by the API.

## 4. Invariants

These hold for every run. They are the basis for the property-based tests in [TESTING_STRATEGY.md](../quality/TESTING_STRATEGY.md).

| ID | Invariant |
| --- | --- |
| INV-1 | Sampled frame numbers are strictly increasing, and their timestamps are non-decreasing. |
| INV-2 | Event `sequence` values in a run are `1..N` with no gaps or duplicates. Ordering by `sequence` equals ordering by `(video_timestamp_seconds, event type order, track_id, zone_id)`. |
| INV-3 | For each `(track_id, zone_id)`, events alternate `zone_entry`, `zone_exit`, starting with `zone_entry`. Every entry has exactly one exit by the end of the run. |
| INV-4 | At most one `zone_dwell_threshold_exceeded` per stay. It lies strictly between that stay's entry and exit in `sequence`, and `dwell_seconds >= threshold_seconds`. |
| INV-5 | If a stay's duration (exit time minus entry time) is less than the threshold, that stay has no dwell event. |
| INV-6 | All zone events for a track lie between its `track_started` and `track_ended`. |
| INV-7 | At most one incident per `(run_id, rule_id, subject_key, start_event_id)`, enforced by a unique constraint. `subject_key` is `zone_id:track_id` for zone rules and the candidate key for candidate rules. |
| INV-8 | Every `event_id` in an incident, finding, or report belongs to the same run as the incident. |
| INV-9 | Every evidence frame reference points to a sampled frame of the same run that exists on disk. |
| INV-10 | Every timestamp that appears in a report also appears on an event or evidence frame of that incident. |
| INV-11 | Re-running with identical config and inputs produces identical detections, events (excluding IDs and wall-clock fields), incidents, and priorities. |
| INV-12 | Raising a zone's dwell threshold never increases the number of `prolonged_presence` incidents for that zone. |

## 5. Additions in version 0.2

Live sources, specialist detection, verification, and alerts add the following. They are part of the contract. The contract is not frozen until the M0 milestone.

### 5.1 Session and run

| Entity | Added fields |
| --- | --- |
| Session | `source_type` (`SessionSourceType`, default `file`), `source_id` (nullable, set for `live`) |
| AnalysisRun | `mode` (`RunMode`) |
| AnalysisRun.config | `detector_bank`: list of `{ name, model, groups, every_n_frames, weights_sha256 }`; `thresholds`: per-group confidence thresholds (`{ group: value }`); `confirm_k`, `confirm_m`, `clear_after_seconds`; `redaction`: `{ face_model, plate_mode ("model" or "fallback"), padding, hold_frames }`; `verification`: `{ crop_redetect, vlm_enabled, vlm_model }`; `alerts`: `{ min_priority, webhook_enabled }`; `policy_version` (`"policy-v2"`) |
| AnalysisRun.progress | For `live` runs `frames_total` and `percent` are null. Added: `elapsed_seconds`, `dropped_frames` |
| AnalysisRun.redaction_stats | Counts only: `frames_redacted`, `frames_dropped`, `faces_blurred`, `plates_blurred`. No coordinates. |

### 5.2 Detection and event

Detection (replaces the single `class_name: "person"` assumption):

```json
{
  "detection_id": "det_01JC8Z...",
  "run_id": "run_01JC8Z9...",
  "frame_number": 570,
  "video_timestamp_seconds": 19.0,
  "captured_at": null,
  "object_group": "hazard_label",
  "class_name": "radioactive",
  "confidence": 0.81,
  "bounding_box": { "x1": 1180, "y1": 300, "x2": 1260, "y2": 380 },
  "track_id": null,
  "source_detector": "signs",
  "attached_to": { "class_name": "drum", "confidence": 0.77, "bounding_box": { "x1": 1100, "y1": 260, "x2": 1340, "y2": 700 } },
  "overlaps_track_id": null
}
```

- `attached_to` is set only for `hazard_label`, and only when the label is at least 60% inside a host box.
- `overlaps_track_id` is set only for weapon-like candidates whose box overlaps a person track's box. It is a position fact, not a statement about the person.
- Faces and license plates never appear as detections or events.
- `captured_at` is set in live mode only.

Event changes:

- `object_type` holds an `ObjectGroup` value. A new `class_name` field holds the class.
- `captured_at` (live runs).
- New attributes:

| Event type | Attributes |
| --- | --- |
| `candidate_detected` | `detector`, `confirmations` (k reached), `window` (m), `peak_confidence`, `attached_to` (optional), `overlaps_track_id` (optional), `subject_key` |
| `candidate_cleared` | `reason`: `absent` or `run_ended`, `duration_seconds`, `peak_confidence`, `subject_key` |

`subject_key` is the candidate key (`group:track_id` for moving groups, `group:class:cell` for static ones). The incident rules use it as the incident's `subject_key`.

### 5.3 Incident

- `rules_triggered[]` may carry the new rule IDs. For candidate rules `threshold_seconds` and `measured_seconds` are null, and the entry adds `object_group`, `class_name`, `peak_confidence`, and `confirmations`.
- Added: `verification_id` (latest, nullable), `alert_id` (nullable), `priority_policy` (`"policy-v2"`), `priority_provisional` (true until the Risk agent confirms the priority).
- The incident `title` is a fixed template per rule, for example "Possible firearm-like object" or "Hazard label: radioactive on drum". Titles never contain words from the prohibited list.

### 5.4 Source

```json
{
  "schema_version": "1.0",
  "source_id": "src_01JC8Z...",
  "name": "Loading dock camera",
  "kind": "rtsp",
  "url_masked": "rtsp://***@192.168.1.20:554/stream1",
  "has_credentials": true,
  "authorization": { "confirmed": true, "confirmed_by": "Demo operator", "confirmed_at": "2026-11-20T09:00:00Z" },
  "status": "online",
  "last_frame_age_seconds": 0.4,
  "created_at": "2026-11-20T09:00:00Z"
}
```

- The create request carries the full `url` once. Responses never return it.
- `authorization.confirmed` must be true to create a source.
- ID prefix: `src`.

### 5.5 Verification

```json
{
  "schema_version": "1.0",
  "verification_id": "ver_01JC8Z...",
  "incident_id": "inc_01JC8Z...",
  "method": "vlm",
  "model": "example-vision-model",
  "verdict": "inconclusive",
  "confidence": "low",
  "object_description": "A dark elongated object near the lower edge of the box.",
  "visible_evidence": ["Elongated shape about 30 cm long"],
  "alternative_explanations": ["Hand tool", "Umbrella handle"],
  "evidence_frames": [{ "run_id": "run_01JC8Z9...", "frame_number": 570 }],
  "generation": { "method": "vlm", "model": "example-vision-model", "prompt_version": "verify-v1", "latency_ms": 3120, "fallback_reason": null },
  "created_at": "2026-11-20T09:01:12Z"
}
```

- `method = crop_redetect` (no model answer) has `confidence` null, `alternative_explanations` empty, a fixed-template `object_description` ("Second-opinion check of the ...: <verdict phrase>."), one fixed `visible_evidence` line ("Second detector: <verdict phrase> (n of m crops)."), and `generation.method = deterministic`.
- `verdict = unavailable` is stored when the check could not run (no detector, no frame), timed out, or failed validation, with `generation.fallback_reason` set.
- Zone incidents (`restricted_entry`, `prolonged_presence`) get one `crop_redetect` record taken on the entry frame. It is display only: no VLM call is made for them and the verdict is never an input to policy-v2. Candidate incidents get the full check (second opinion, optional VLM), and their verdict can move the priority between tiers.
- Text fields are validated: schema with `extra="forbid"`, 1 to 600 characters, no prohibited or identity terms. Descriptions describe the object, not people.
- ID prefix: `ver`. Crops are never stored: verification works on in-memory crops of redacted frames.

### 5.6 Alert

```json
{
  "schema_version": "1.0",
  "alert_id": "alr_01JC8Z...",
  "incident_id": "inc_01JC8Z...",
  "level": "urgent",
  "status": "active",
  "message": "Review recommended (urgent): possible firearm-like object at CAM-LOADING, 00:19.0. Automated check: inconclusive. Human review required.",
  "channels": [
    { "channel": "in_app", "delivered": true, "at": "2026-11-20T09:01:13Z" },
    { "channel": "webhook", "delivered": false, "at": null, "error": "not configured" }
  ],
  "acknowledged_by": null,
  "acknowledged_at": null,
  "acknowledged_note": null,
  "created_at": "2026-11-20T09:01:13Z",
  "updated_at": "2026-11-20T09:01:13Z"
}
```

- `message` comes from a fixed template. It is never written by a model.
- `level`: `urgent` for high priority, `notice` for medium.
- Acknowledging an alert is a human decision stored with the reviewer name. It does not change the incident status.
- ID prefix: `alr`.

### 5.7 New invariants

| ID | Invariant |
| --- | --- |
| INV-13 | Every image stored on disk or returned by the API is the output of the redaction stage. |
| INV-14 | A frame whose redaction did not complete is never stored, served, analyzed, or sent. |
| INV-15 | Faces and license plates never appear as detections, events, or stored crops. |
| INV-16 | Alert messages and incident titles come from fixed templates. |
| INV-17 | Every image sent to a vision-language model is a redacted crop. |
| INV-18 | `review_priority` is the output of policy `policy-v2` over structured inputs. No model text sets it. |
| INV-19 | A verification verdict never lowers a priority below `low` and never changes an incident status. For zone incidents it does not change the priority at all. |
| INV-20 | Source responses never contain the stream URL with credentials. |
