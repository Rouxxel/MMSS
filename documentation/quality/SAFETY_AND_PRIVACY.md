# MMSS Safety, Privacy, and Responsible Use

| Field | Value |
| --- | --- |
| Document version | 0.1 (draft) |
| Last updated | 2026-11-07 |
| Related | [PRD.md](../product/PRD.md), [AGENTS.md](../../AGENTS.md), [DATA_CONTRACTS.md](../technical/DATA_CONTRACTS.md) |

MMSS is a decision-support tool. It does not replace trained security personnel and does not make decisions about people. This document turns the blueprint's safety principles into concrete, testable rules. The planned `.kiro/steering/ai-safety.md` steering file should summarize this document and link to it.

---

## 1. Prohibited capabilities

These must not be built, added as stretch goals, or enabled by configuration.

| ID | Prohibited | Enforcement |
| --- | --- | --- |
| PROH-1 | Facial recognition, face detection for identification, or face embeddings | No face models in dependencies. Steering rule. Code review. |
| PROH-2 | Identity matching or linking a track to a real-world person | Track IDs are integers scoped to a run. No appearance embeddings are stored. |
| PROH-3 | Cross-video or cross-camera re-identification | Tracker without appearance features (ByteTrack). |
| PROH-4 | Inferring intent, guilt, or "threat level" of a person | Priority is computed from rule data only. Prohibited-language check. |
| PROH-5 | Demographic inference (age, gender, ethnicity, and similar) | Grounding validator rejects such content. No such models. |
| PROH-6 | Autonomous actions (alarms, notifications to third parties, dispatch) | No outbound integrations in the codebase. |
| PROH-7 | Weapon or definitive threat classification | Out of scope. No such classes in the detector filter. |
| PROH-8 | Sending video frames or images to an LLM | Context builders accept only structured data. A unit test asserts that no context contains bytes or image paths. |

## 2. Human-in-the-loop rules

1. Every incident ends in `awaiting_human_review` or `analysis_incomplete`. Nothing auto-acknowledges or auto-dismisses.
2. Review priority is labeled "Review priority" everywhere, never "risk", "threat", or "severity".
3. The incident view shows next to every priority: "Priority reflects configured site rules. It does not indicate intent."
4. Operators can acknowledge, dismiss (with a reason), and annotate. These actions are append-only.
5. Human decisions are visually distinct from observations and AI interpretations (see [ARCHITECTURE.md](../technical/ARCHITECTURE.md), section 10.4).

## 3. Explainability requirements

Every incident must show:

- Original video timestamps for each event.
- The event records that make up the incident.
- Evidence frames with the tracked box annotated.
- The configured rules that were triggered, with threshold and measured value.
- Each agent's findings and how they were generated (`deterministic`, `llm`, or `template_fallback`).
- Uncertainties and limitations, including the fixed authorization statement.

## 4. Language rules

Generated text and UI copy describe observable facts in neutral terms.

### 4.1 Preferred wording

| Use | Instead of |
| --- | --- |
| anonymous track #17 | suspect, intruder, individual #17 |
| person detected | suspicious person |
| entered the configured zone | trespassed, broke in |
| remained in the zone for 43 s | loitered, lurked |
| review recommended | threat detected, alarm |
| review priority: medium | risk level: medium, danger |
| the video does not show whether the person was authorized | unauthorized person |

### 4.2 Prohibited terms in generated text

The grounding validator rejects LLM output that contains any of these words or their inflections:

`intruder`, `suspect`, `suspicious`, `criminal`, `crime`, `thief`, `theft`, `burglar`, `trespasser`, `trespassing`, `malicious`, `intent`, `intends`, `intention`, `threat`, `threatening`, `dangerous`, `danger`, `loiter`, `loitering`, `lurking`, `illegal`, `unauthorized`, `guilty`.

The list lives in `backend/app/llm/prohibited_terms.py` and is shared by tests. Fixed system text (such as the limitations statement and the priority disclaimer) is exempt because it uses some of these words to negate them, for example "does not indicate intent".

## 5. Data handling

### 5.1 What is stored and where

| Data | Location | Retention |
| --- | --- | --- |
| Uploaded video | `${DATA_DIR}/sessions/{id}/video/` on the local Docker volume | Until the session is deleted |
| Sampled frames and evidence images | `${DATA_DIR}/sessions/{id}/runs/{run_id}/` | Until the session is deleted |
| Detections, events, incidents, findings, reports, reviews | PostgreSQL volume | Until the session is deleted |
| LLM requests | Sent to the configured endpoint. Contain structured event text only. | Subject to the LLM provider's policy |
| Logs | Container stdout | Not persisted by MMSS. Logs contain IDs and counts, never frame data or API keys. |

The README and the upload screen state where files are stored: "Videos are stored locally on this machine in the MMSS data volume and are never uploaded elsewhere."

### 5.2 Deletion

- `DELETE /api/sessions/{id}` removes all of the above for that session.
- The UI provides a delete action on the session list and in the workspace, with a confirmation dialog.
- `docker compose down -v` removes all data volumes. The README documents this.

### 5.3 Exposure

- Ports bind to `127.0.0.1` only. No public URLs for videos or frames.
- No analytics, telemetry, or third-party scripts in the frontend.

### 5.4 LLM data egress

- Only structured fields are sent: event types, display times, track numbers, zone names, thresholds, measured values, and quality notes.
- Session name, camera ID, location, and zone name are user-entered and are sent. The upload screen notes that these fields may be shared with the configured LLM provider when the LLM is enabled.
- With `LLM_ENABLED=false`, nothing leaves the machine.

## 6. Sample and demo videos

- Use footage the team recorded with the informed consent of everyone visible, in a location the team is allowed to film, or footage whose license explicitly allows this use.
- Record each video's source, license, and consent status in `sample-videos/README.md`.
- Do not commit videos to the repository unless their license allows redistribution. Otherwise provide download instructions.
- Do not use footage of real security incidents, minors, or people who did not consent.
- Prefer simulated scenarios (team members acting out the scenario) over real surveillance footage.

## 7. Reliability safeguards

| Safeguard | Where |
| --- | --- |
| Detector confidence threshold, validated range `[0.05, 0.95]` | Run config |
| Debounced zone transitions | Zone state machine |
| Track gaps and coverage reported as uncertainty | Vision Analysis Agent |
| LLM output never treated as ground truth | Grounding validator, deterministic priority |
| All agent outputs schema-validated | Orchestrator |
| Deterministic rules kept in separate modules from LLM code | `events/`, `incidents/` have no dependency on `llm/` (checked by an import-linter rule or a unit test) |
| Processing errors and incomplete investigations recorded | `run.error`, `frames_failed`, `analysis_incomplete` status |

## 8. Limitations to communicate

The README and the Devpost write-up should state:

- MMSS analyzes prerecorded video only. It is not a live monitoring system.
- Detection and tracking make mistakes: missed detections, false detections, and track ID switches.
- Zone membership is estimated from a 2D box, not from 3D position.
- A review priority reflects configured rules, not the importance or danger of a situation.
- The system has no authentication and is intended for local, single-user use.