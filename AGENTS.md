# MMSS Runtime Agents

| Field | Value |
| --- | --- |
| Document version | 0.1 (draft) |
| Last updated | 2026-11-07 |
| Related | [ARCHITECTURE.md](documentation/technical/ARCHITECTURE.md) section 7, [DATA_CONTRACTS.md](documentation/technical/DATA_CONTRACTS.md) section 3.9, [SAFETY_AND_PRIVACY.md](documentation/quality/SAFETY_AND_PRIVACY.md) |

This document covers the agents that run **inside MMSS** at analysis time. Development-time Kiro agents (Architect, Vision Engineer, and so on) are a separate topic and are not described here.

---

## 1. Design summary

Each agent has a **deterministic core** and an optional **LLM narrative layer**.

| Agent | Deterministic core (always runs) | LLM layer (only when `LLM_ENABLED=true`) |
| --- | --- | --- |
| Vision Analysis | Track coverage, confidence statistics, gaps, boundary proximity | None in MVP |
| Behavior Analysis | Pattern match of the event sequence against the triggered rule | Plain-language explanation of the sequence |
| Safety and Risk Assessment | Priority from the policy table, list of conflicting or weak evidence | Plain-language explanation of the priority basis |
| Incident Investigator | Timeline, evidence frame selection, report assembly | Incident summary paragraph |

Consequences:

- With the LLM off, every incident still gets findings, a priority, and a full report built from templates.
- The LLM can never change a priority, a timestamp, a track ID, a rule result, or the evidence list. It only writes text, and that text is checked.
- The blueprint lists the Vision Analysis Agent as an agent, and also says the detection pipeline must work without an LLM. MMSS resolves this by making the Vision Analysis Agent fully deterministic in the MVP. It is still an agent in the sense that it receives a scoped context and returns an `AgentFinding`.

## 2. Common contract

### 2.1 Interface

```python
class Agent(Protocol):
    name: AgentName
    version: str

    def run(self, context: AgentContext, llm: LLMClient | None) -> AgentFinding: ...
```

- Each agent has its own `AgentContext` subtype (section 4). The orchestrator builds it; agents never query the database.
- Agents are pure functions of their context plus the LLM response. They have no side effects.
- `run` must not raise. Exceptions are caught by the orchestrator and turned into a finding with `status = failed`.

### 2.2 What every context contains

- `incident_id`, `run_id`, rule(s) triggered with thresholds and measured values.
- The incident's events, each with `event_id`, `event_type`, `video_timestamp_seconds`, a preformatted `display_time`, `track_id`, `zone_name`, and `confidence`.
- An `allowed_references` block: the set of event IDs, track IDs, display times, and frame numbers the agent may mention.

What a context never contains: images, raw video, other incidents, other sessions, file paths, or configuration secrets.

### 2.3 Output

An `AgentFinding` as defined in [DATA_CONTRACTS.md](documentation/technical/DATA_CONTRACTS.md), section 3.9, with agent-specific data in `output`.

## 3. LLM guardrails

### 3.1 Request rules

- System prompt states the role, the neutral-language rules, the prohibited terms, and that only `allowed_references` may be cited.
- The incident data is sent as a JSON object in the user message. User-entered strings (session name, location, zone name) are inside that JSON as data, never in the instructions.
- Structured output with a JSON schema when the server supports it, otherwise JSON mode.
- Temperature 0. Max output tokens 600. Timeout `LLM_TIMEOUT_SECONDS`.
- Prompts are versioned files in `backend/app/agents/prompts/` (for example `behavior-v1.md`). The version is recorded in `generation.prompt_version`.

### 3.2 Grounding validator

Every LLM response passes these checks before it is accepted.

| Check | Rule |
| --- | --- |
| Schema | Parses into the agent's response model with `extra="forbid"`. |
| Event references | Every `event_id` in `event_ids` or `basis_event_ids` is in `allowed_references.event_ids`. |
| Track references | Every `#<number>` or "track <number>" in text is in `allowed_references.track_ids`. |
| Time references | Every time-like token (`mm:ss`, `mm:ss.s`, `h:mm:ss`, `<n> s`, `<n> seconds`) matches an allowed display time or measured value, within 0.1 s. |
| Frame references | Every frame number cited is in `allowed_references.frame_numbers`. |
| Prohibited language | No prohibited term from [SAFETY_AND_PRIVACY.md](documentation/quality/SAFETY_AND_PRIVACY.md), section 4 (case-insensitive, word boundaries). |
| Identity | No attempt to describe identity: names, faces, ethnicity, gender, age estimates, clothing-based identification. Checked with a keyword list; flagged outputs are rejected. |
| Length | Each text field 1 to 600 characters. |

### 3.3 Failure handling

1. If validation fails, retry once. The retry includes the list of violations.
2. If the retry fails, or the request times out or errors, use the agent's template text.
3. Record `generation.method = template_fallback` and `generation.fallback_reason` (for example `grounding:unknown_track_id`).
4. The finding's `status` stays `completed`, because the deterministic core succeeded. The UI marks the text as "AI interpretation (template)".

## 4. Agents

### 4.1 Vision Analysis Agent

**Purpose:** report how trustworthy the visual data behind this incident is.

**Context:** the incident track's `Track` record, per-frame confidence series for that track within the incident window, gaps (runs of sampled frames where the track was not observed), the anchor point's minimum distance to the zone boundary during the stay, and the run's `frames_failed`.

**Deterministic logic:**

| Signal | Rule | Effect |
| --- | --- | --- |
| Coverage | `observed_frames / expected_frames` within the incident window | Below 0.85: uncertainty "Track was observed in N% of sampled frames during the stay." |
| Longest gap | Longest unobserved run in seconds | 1.0 s or more: uncertainty naming the gap's start time and length. |
| Low confidence | Share of the track's detections below 0.5 | Above 20%: uncertainty "Detection confidence was below 0.5 in N% of frames." |
| Boundary proximity | Anchor within 0.02 (normalized) of the zone edge for more than 30% of the stay | Uncertainty "The tracked position stayed close to the zone boundary; small position errors could change entry or exit times." |
| Frame failures | `frames_failed > 0` in the incident window | Uncertainty naming the count. |

**Output (`output` field):**

```json
{ "coverage": 0.98, "longest_gap_seconds": 0.4, "low_confidence_share": 0.03, "boundary_proximity_share": 0.05, "evidence_quality": "good" }
```

`evidence_quality` is `good` (no uncertainty triggered), `limited` (one triggered), or `poor` (two or more triggered, or coverage below 0.6).

**Recommended next step:** always `human_review_recommended` if `evidence_quality` is `poor`, otherwise not set by this agent (null).

### 4.2 Behavior Analysis Agent

**Purpose:** describe the observed sequence and confirm which configured pattern it matches.

**Context:** ordered incident events, rule definitions, measured dwell, and the Vision finding's `evidence_quality` and uncertainties.

**Deterministic logic:**

- Verify the expected pattern for each rule:
  - `restricted_entry`: `zone_entry` then `zone_exit`.
  - `prolonged_presence`: `zone_entry`, then `zone_dwell_threshold_exceeded`, then `zone_exit`.
- Record `pattern_matched` (true or false) and the event IDs in order. A false result is a pipeline bug and makes the finding `failed` with error `pattern_mismatch`.
- Record the exit reason. `track_lost` or `video_end` adds an uncertainty: "The track was lost at <time>; the actual exit time is unknown."
- Record `excess_seconds = measured_seconds - threshold_seconds`.

**LLM layer:** writes 1 to 3 sentences explaining the sequence in neutral language, as an `interpretation` with `basis_event_ids`.

**Template fallback:** "Anonymous track #{track_id} entered {zone_name} at {entry_time} and {exit_phrase} at {exit_time}, a stay of {dwell} s. This matches the configured {rule_label} rule (threshold {threshold} s)."

**Output:**

```json
{ "pattern_matched": true, "rule_id": "prolonged_presence", "ordered_event_ids": ["evt_a", "evt_b", "evt_c"], "exit_reason": "left_zone", "excess_seconds": 13.0 }
```

### 4.3 Safety and Risk Assessment Agent

**Purpose:** assign a review priority from a documented policy and explain it.

**Context:** rules triggered with thresholds and measured values, Behavior output, Vision output, and the zone's rule configuration.

**Policy table (version `policy-v1`):**

| Policy | Condition | Priority |
| --- | --- | --- |
| P-1 | `prolonged_presence` and `measured_seconds >= 2 x threshold_seconds` | `high` |
| P-2 | `prolonged_presence` and `measured_seconds < 2 x threshold_seconds` | `medium` |
| P-3 | `restricted_entry` only | `low` |

Policies are evaluated top to bottom; the first match wins.

Evidence quality never raises priority. It does not lower it either, because a weak track in a restricted zone still needs a human look. Instead:

- `evidence_quality` of `limited` or `poor` is listed under "conflicting or insufficient evidence".
- `recommended_next_step` is `human_review_recommended` for `high` and `medium`, and `human_review_optional` for `low`, unless Vision recommended review.

**LLM layer:** explains the basis in 1 to 2 sentences, citing the policy ID and the measured value. It must state that priority reflects configured rules and does not indicate intent.

**Template fallback:** "Priority {priority} under {policy_id}: the track remained {measured} s against a {threshold} s threshold. Priority reflects configured site rules only and does not indicate intent."

**Output:**

```json
{ "review_priority": "medium", "policy_id": "P-2", "policy_version": "policy-v1", "insufficient_evidence": [] }
```

The orchestrator copies `review_priority` onto the incident.

### 4.4 Incident Investigator Agent

**Purpose:** reconstruct the incident and produce the report.

**Context:** all incident events, the track's `track_started` and `track_ended` events, all three previous findings, and frame candidates.

**Deterministic logic:**

- **Timeline:** the track's `track_started` (if within 30 s before entry), then the incident events in sequence order, then `track_ended` (if within 10 s after exit). Descriptions come from fixed templates per event type.
- **Evidence frames** (in this order, deduplicated, max 6):
  1. Entry frame.
  2. Dwell threshold frame (if any).
  3. Exit frame, or last observed frame if the exit reason is `track_lost` or `video_end`.
  4. Highest-confidence frame of the track during the stay.
  5. Up to two frames at the start and end of the longest gap, if the Vision agent flagged one.
- **Uncertainties:** union of all agents' uncertainties, deduplicated, plus the fixed authorization statement: "The video does not establish whether the person was authorized to be in the area."
- **Report:** assembled per [DATA_CONTRACTS.md](documentation/technical/DATA_CONTRACTS.md), section 3.10, including the fixed `limitations` text.

**LLM layer:** writes the `summary` paragraph (2 to 4 sentences) from the timeline, rules, priority, and uncertainties.

**Template fallback:** "{title}. Anonymous track #{track_id} entered {zone_name} at {entry_time} and {exit_phrase} at {exit_time} ({dwell} s). The configured {rule_label} condition was met. Review priority: {priority} ({policy_id}). {uncertainty_count} uncertainties are listed below."

**Output:** `{ "report_id": "rpt_...", "evidence_frame_count": 4, "timeline_entries": 5 }`. The report itself is stored in `reports`.

## 5. Orchestrator

The orchestrator is deterministic Python in `backend/app/orchestration/`.

### 5.1 Responsibilities (mapped to the blueprint)

| Blueprint responsibility | Implementation |
| --- | --- |
| Receive structured events | Incident rules call `open_incident` and `close_incident_sequence` during the pipeline. |
| Validate event schemas | Events are Pydantic models at creation. The orchestrator re-validates when loading an incident. |
| Group related events into incidents | Grouping key `(run_id, rule_id, zone_id, track_id, entry_event_id)`. |
| Trigger specialist agents | `investigate_incident` job runs the four agents in order. |
| Pass only required context | One context builder per agent (section 4). |
| Validate agent outputs | Pydantic plus grounding validator. Output that fails is never stored as `llm`. |
| Combine findings | Copies priority and summary onto the incident. Stores all findings and the report. |
| Prevent duplicates | Unique constraint on the grouping key. `investigate_incident` is skipped if findings already exist for that incident and agent version. |
| Store results | One transaction per agent step, so partial progress survives a crash. |
| Notify the frontend | Updates `incidents.updated_at` and status. The frontend polls. |

### 5.2 Step failure rules

| Failed step | Later steps | Incident status |
| --- | --- | --- |
| Vision | Behavior, Risk, Investigator still run; Vision output treated as `evidence_quality = unknown` | `analysis_incomplete` |
| Behavior | Risk runs using rule data only; Investigator runs | `analysis_incomplete` |
| Risk | Priority stays null; Investigator runs and the report says "priority unavailable" | `analysis_incomplete` |
| Investigator | No report. Incident shows events and findings. | `analysis_incomplete` |

An incident in `analysis_incomplete` can still be reviewed.

## 6. Testing agents

- Every agent's deterministic core is unit tested with handcrafted contexts.
- Templates are snapshot tested.
- The grounding validator is property tested: for random outputs containing references outside `allowed_references`, it always rejects. See [TESTING_STRATEGY.md](documentation/quality/TESTING_STRATEGY.md).
- The `StubClient` returns scripted responses, including deliberately invalid ones, to test retry and fallback paths.
- A small manual evaluation set (10 incidents) is reviewed before the demo for tone and accuracy with the real model.