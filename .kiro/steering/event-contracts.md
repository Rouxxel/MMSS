---
inclusion: fileMatch
fileMatchPattern: "{backend/src/models/**,contracts/**,frontend/lib/api/**}"
---

# MMSS event and contract conventions

Full detail: #[[file:documentation/technical/DATA_CONTRACTS.md]]

This file loads when you work on `backend/src/models/**`, `contracts/**`, or `frontend/lib/api/**`. If your Kiro version does not support brace patterns, change `fileMatchPattern` to `backend/src/models/**`.

## Conventions

| Topic | Rule |
| --- | --- |
| Field names | `snake_case` in JSON and Python. The frontend uses generated types as-is. |
| IDs | Prefixed ULIDs: `ses`, `vid`, `zon`, `run`, `det`, `evt`, `inc`, `fnd`, `rpt`, `rev`, `job`. |
| Track IDs | Integers, unique within a run only. |
| Frame references | `{ "run_id": "...", "frame_number": 120 }`. |
| Time | `video_timestamp_seconds` float, 3 decimals. Wall-clock fields are ISO 8601 UTC. |
| Coordinates | Boxes in source pixels (`x1 < x2`, `y1 < y2`). Zone polygons normalized to `[0.0, 1.0]`. |
| Confidence | Float in `[0.0, 1.0]`. |
| Enums | Lowercase `snake_case`. Unknown values are rejected. |
| Validation | `extra="forbid"` on inbound contracts and agent outputs. |

## Key enums

- `EventType`: `track_started`, `zone_entry`, `zone_dwell_threshold_exceeded`, `zone_exit`, `track_ended` (this is also the tie-break order at equal timestamps).
- `RunStatus`: `queued`, `processing`, `investigating`, `completed`, `completed_with_errors`, `failed`, `cancelled`.
- `IncidentStatus`: `open`, `pending_analysis`, `analyzing`, `awaiting_human_review`, `analysis_incomplete`, `acknowledged`, `dismissed`.
- `ReviewPriority`: `low`, `medium`, `high`.
- `GenerationMethod`: `deterministic`, `llm`, `template_fallback`.
- `ReviewAction`: `acknowledge`, `dismiss`, `annotate`.

The full list is in DATA_CONTRACTS section 2.

## Invariants (test with Hypothesis or fast-check)

| ID | Invariant |
| --- | --- |
| INV-1 | Sampled frame numbers strictly increase; timestamps never decrease. |
| INV-2 | Event `sequence` is `1..N` with no gaps; it matches the documented sort key. |
| INV-3 | Per track and zone, events alternate entry and exit, starting with entry; every entry is closed. |
| INV-4 | At most one dwell event per stay, between its entry and exit, with `dwell_seconds >= threshold_seconds`. |
| INV-5 | A stay shorter than the threshold has no dwell event. |
| INV-6 | Zone events for a track lie between its `track_started` and `track_ended`. |
| INV-7 | At most one incident per `(run_id, rule_id, zone_id, track_id, entry_event_id)`. |
| INV-8 | Every `event_id` in an incident, finding, or report belongs to the incident's run. |
| INV-9 | Every evidence frame reference points to an existing sampled frame of the same run. |
| INV-10 | Every timestamp in a report appears on an event or evidence frame of that incident. |
| INV-11 | Identical config and inputs produce identical detections, events, incidents, and priorities. |
| INV-12 | Raising a dwell threshold never increases `prolonged_presence` incidents. |

## Contract change protocol

1. Pydantic models in `backend/src/models/` are the source of truth. `documentation/technical/DATA_CONTRACTS.md` describes them.
2. Every top-level contract has `schema_version`. Additive optional fields keep `1.x`. Removing or renaming a field, or changing its meaning, is `2.0`.
3. After the M0 freeze (Nov 9), changes are additive only unless both team members agree.
4. Every model change regenerates `contracts/openapi.json` (`python scripts/export_openapi.py` from `backend/`) in the same commit.
5. The frontend regenerates types with `npm run gen:api` after pulling a contract change.
