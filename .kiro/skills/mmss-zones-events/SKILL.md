---
name: mmss-zones-events
description: "How to implement zone geometry, the zone state machine, track lifecycle, event sequencing, and incident rules in MMSS. Use when writing or changing anything in backend/src/zones, events, or incidents, when debugging wrong entry, exit, or dwell times, event ordering and after_sequence polling, debouncing, or duplicate incidents. Includes two spec ambiguities to resolve before coding task B10."
---

# Zones, events, and incident rules

Spec: `documentation/technical/ARCHITECTURE.md` sections 5.2 and 5.3. Invariants: `documentation/technical/DATA_CONTRACTS.md` section 4. These modules are pure Python: no database, no files, no `llm` imports, no OpenCV. They take plain values and return plain values so Hypothesis can hammer them.

## Geometry (`src/zones/geometry.py`)

```python
from shapely.geometry import Point, Polygon
from shapely.validation import explain_validity

def build_polygon(points: list[tuple[float, float]]) -> Polygon:
    if len(points) > 1 and points[0] == points[-1]:
        points = points[:-1]                         # drop an explicit closing point
    if not 3 <= len(points) <= 32:
        raise ZoneInvalid("point_count")
    poly = Polygon(points)
    if not poly.is_valid:                            # self-intersection, etc.
        raise ZoneInvalid(explain_validity(poly))
    if poly.area <= 0.0005:
        raise ZoneInvalid("too_small")
    return poly

def anchor(box, width: int, height: int) -> tuple[float, float]:
    return ((box.x1 + box.x2) / 2 / width, box.y2 / height)    # bottom-center, normalized

def is_inside(poly: Polygon, pt: tuple[float, float]) -> bool:
    return poly.covers(Point(pt))                    # boundary counts as inside (OQ-2)
```

- Coordinates are normalized `[0, 1]`. Convert boxes with the source width and height, not the stored frame size.
- Use `covers`, not `contains`, so boundary points count as inside.
- Build the polygon once per run and reuse it.

## Zone state machine (`src/zones/state_machine.py`, one instance per track and zone)

States: `Outside`, `EnteringPending`, `Inside`, `ExitingPending`. Input per sampled frame: `(timestamp, inside: bool | None)` where `None` means the track was not observed this frame.

Rules:

- Entry needs `entry_confirm_frames` consecutive inside frames (default 2). The `zone_entry` timestamp is the first inside frame of that run, not the confirmation frame.
- Exit needs `exit_confirm_frames` consecutive outside frames. The `zone_exit` timestamp is the first outside frame of that run.
- A flicker shorter than the confirm count changes nothing and emits nothing.
- A track that is unobserved for a frame neither confirms nor breaks a pending run. Lifecycle code decides when it is lost.
- Never emit entry for a track that disappears while `EnteringPending`.
- On track loss while `Inside`: `zone_exit`, reason `track_lost`, timestamp = last seen. At video end: reason `video_end`, timestamp = last frame where the track was seen. On loss while `ExitingPending`: confirm the exit as `left_zone` at the pending start.

The machine returns candidate events. It does not number them.

## Two ambiguities to resolve before B10

Both come from the docs not being fully consistent. Write the failing test first, then pick the rule and update `ARCHITECTURE.md` in the same commit.

### 1. Event numbering versus live emission

Entries, exits, and track-lost exits are discovered late but carry earlier timestamps (an entry is confirmed one frame after it started). INV-2 says `sequence` order equals sort-key order. If you number events as you emit them, a late event with an earlier timestamp gets a higher sequence, which breaks INV-2 and confuses `after_sequence` polling.

Recommended rule: a hold-back buffer in the emitter.

- Collect candidate events with their final timestamps and sort keys `(timestamp, event type order, track_id, zone_id)`.
- Compute a watermark each frame: the minimum of the current frame time, the start time of every pending run in any state machine, and the last-seen time of every track that is unseen but not yet declared lost.
- Release (number and persist) only events with timestamp strictly below the watermark, in sort order. At the end of the video, release everything.
- Sequence numbers are assigned at release. Run incident rules on released events only.

Cost: events appear in the UI about one sampled frame (about 0.2 s at 5 fps) late. Property test P-7 checks that sequence order equals sort order for random scripts.

### 2. Dwell crossing while `ExitingPending`

`ARCHITECTURE.md` says dwell keeps counting during `ExitingPending`, but the diagram emits the dwell event only from `Inside`. If the threshold is crossed while an exit is pending and the exit is then confirmed at an earlier timestamp, a dwell event would sort after its own exit, which breaks INV-4.

Recommended rule:

- Define stay duration as `exit_ts - entry_ts`.
- When the threshold is crossed while `Inside`, emit the dwell event at that frame.
- If it is crossed while `ExitingPending`, hold it. If the track returns to `Inside`, emit it with the held timestamp. If the exit is confirmed, emit it only when its held timestamp is less than or equal to the exit timestamp; otherwise drop it. Test with P-3 and P-4.

## Track lifecycle (`src/events/track_lifecycle.py`)

- `track_started` at the first frame a track ID appears.
- A track is lost when unseen for `track_lost_timeout_seconds` (default 2.0), measured in video time from its last seen frame. Then `track_ended`, reason `track_lost`, timestamp = last seen.
- At the end of the video, every live track ends with reason `video_end`.
- IDs of dropped tracks are never reused within a run (the tracker guarantees this; assert it in tests).

## Incident rules (`src/incidents/rules.py`)

| Rule | Opens when | Closes when |
| --- | --- | --- |
| `prolonged_presence` | dwell event released for a zone with a threshold | matching `zone_exit` |
| `restricted_entry` | `zone_entry` released for a zone with `alert_on_entry` | matching `zone_exit` |

- Key: `(run_id, rule_id, zone_id, track_id, entry_event_id)`. The database unique constraint is the safety net; the code checks first.
- Both rules on one stay make one incident with both rules listed. Opening on entry then receiving the dwell event upgrades `restricted_entry` to `prolonged_presence` (title and rule list change, ID stays).
- `measured_seconds` for the incident is the `dwell_seconds` of the exit event (`exit_ts - entry_ts`), not the dwell event's own value.
- Closing sets `pending_analysis` and enqueues `investigate_incident`. Cancel and video end close incidents with `video_end` semantics.
- Titles come from fixed templates per rule. Never from an LLM.
- Entry with `alert_on_entry` off never opens an incident (OQ-4). The entry and exit events are still recorded.

## Priority policy (`policy-v2`)

The pure function lives in `src/incidents/policy.py`. The full table (P-1 to P-11) is in `documentation/technical/DETECTION_PIPELINE.md` section 8.1.

```python
def priority_for(rule_id: str, *, measured: float | None = None, threshold: float | None = None,
                 verdict: str = "unavailable", detector_confidence: float = 0.0,
                 label_class: str | None = None) -> tuple[str, str]:
    if rule_id == "prolonged_presence":
        return ("high", "P-1") if measured >= 2 * threshold else ("medium", "P-2")
    if rule_id == "restricted_entry":
        return ("low", "P-3")
    if rule_id == "weapon_candidate":
        if verdict == "confirmed" and detector_confidence >= 0.5:
            return ("high", "P-4")
        return ("low", "P-6") if verdict == "not_confirmed" else ("medium", "P-5")
    if rule_id == "fire_or_smoke":
        return ("high", "P-7") if verdict == "confirmed" else ("medium", "P-8")
    if rule_id == "hazard_label":
        return ("medium", "P-9") if label_class in {"radioactive", "biohazard", "explosive", "toxic"} else ("low", "P-10")
    return ("low", "P-11")      # animal_presence
```

- The same function gives the provisional priority when an incident opens and the final priority in the Risk agent.
- Boundary: exactly `2 x threshold` is `high`. Evidence quality never changes priority.
- A verdict can move a candidate between the tiers above. It never dismisses an incident and never lowers a priority below `low` (INV-19).
- Property P-18: the function is total (every rule and verdict combination returns a priority).

## Candidate events (v0.2)

- Candidate events come from `perception/confirmation.py`: `candidate_detected` when a candidate has `k` hits in `m` frames, `candidate_cleared` after `clear_after_seconds` without a hit or when the run ends.
- Event type order for ties at the same timestamp: `track_started`, `candidate_detected`, `zone_entry`, `zone_dwell_threshold_exceeded`, `zone_exit`, `candidate_cleared`, `track_ended`.
- Candidate rules (`weapon_candidate`, `fire_or_smoke`, `hazard_label`, `animal_presence`) open on `candidate_detected` and close on `candidate_cleared` or the end of the run. Dedup key: `(run_id, rule_id, subject_key, start_event_id)` where `subject_key` is the zone ID for zone rules and `object_group + track_id` (or the static key) for candidate rules.
- Candidate events go through the same hold-back emitter, so `sequence` order stays equal to sort-key order.
- Zones apply to the groups listed in the zone rules (default `["person"]`).
## Tests that matter

| Test | Invariant |
| --- | --- |
| P-2 events alternate entry and exit and every entry closes | INV-3 |
| P-3 and P-4 dwell is single, bounded, and absent for short stays | INV-4, INV-5 |
| P-5 a larger threshold never adds incidents | INV-12 |
| P-6 same input twice gives the same events | INV-11 |
| P-7 sequence is 1..N and matches the sort key | INV-2 |
| Scenarios S-1 to S-8 with `FakeDetector` and `PassthroughTracker` | PRD scenarios |

Generators: random boolean observation sequences with random gaps, thresholds in `[1, 120]`, sampling rates in `[1, 10]`.

## Pitfalls

- Using wall-clock time anywhere in these modules.
- Comparing floats for equality. Round timestamps to 3 decimals when they are created and compare with a small tolerance in tests.
- Forgetting that `dwell_seconds` in the event attributes must be at least the threshold.
- Letting the state machine see frames in a different order than timestamps.
