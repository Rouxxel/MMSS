# MMSS Safety, Privacy, and Responsible Use

| Field | Value |
| --- | --- |
| Document version | 0.2 (draft) |
| Last updated | 2026-11-07 |
| Related | [PRD.md](../product/PRD.md), [RUNTIME_AGENTS.md](../technical/RUNTIME_AGENTS.md), [DATA_CONTRACTS.md](../technical/DATA_CONTRACTS.md), [PRIVACY_REDACTION.md](PRIVACY_REDACTION.md), [DETECTION_PIPELINE.md](../technical/DETECTION_PIPELINE.md), [LIVE_SOURCES.md](../technical/LIVE_SOURCES.md) |

MMSS is a decision-support tool. It does not replace trained security personnel and does not make decisions about people. This document turns the safety principles into concrete, testable rules. The steering file `.kiro/steering/ai-safety.md` summarizes it.

What changed in version 0.2: live cameras, weapon and hazard candidates, face and plate redaction, optional vision-language verification, and operator alerts are now in scope. The rules below were rewritten to allow exactly those things and nothing wider.

---

## 1. Prohibited capabilities

These must not be built, added as stretch goals, or enabled by configuration.

| ID | Prohibited | Enforcement |
| --- | --- | --- |
| PROH-1 | Face recognition, face matching, face embeddings, face attributes, or storing face crops. Face detection is allowed only inside the redaction stage, only to find where to blur. | Face model is a detector only. Landmarks are discarded. Faces are never saved as detections. Code review and tests. |
| PROH-2 | Identity matching or linking a track to a real-world person | Track IDs are integers scoped to a run. No appearance embeddings. |
| PROH-3 | Cross-video or cross-camera re-identification | Trackers without appearance features (ByteTrack). |
| PROH-4 | Inferring intent, guilt, or "threat level" of a person | Priority comes from policy over structured inputs. Language check. Objects are candidates, people are not labeled. |
| PROH-5 | Demographic inference (age, gender, ethnicity, and similar) | Validators reject such content. No such models. |
| PROH-6 | Autonomous actions that affect other people or third parties: calling emergency services, sirens, door locks, lockdowns, messages to anyone except the operator's own configured channel | No such integrations in the codebase. Alerts go to the operator only. |
| PROH-7 | Declaring that a person is armed, dangerous, or a threat. Weapon outputs are candidates about objects, with confidence and verification status. | Contract uses `*_candidate` groups. Prohibited words. Wording rules. |
| PROH-8 | Sending unredacted pixels anywhere, or sending any pixels to a text LLM. Only blurred candidate crops may go to the optional vision-language model. | `RedactedFrame` type. Tests that the vision client rejects other types. Text agent contexts hold no bytes or paths. |
| PROH-9 | Searching for, scanning, enumerating, or connecting to cameras the operator does not own or is not authorized to use | Sources are added by hand with an authorization confirmation. No discovery code. |
| PROH-10 | Storing, serving, or sending a frame whose redaction did not complete | Fail-closed redaction. Tests. |
| PROH-11 | Storing a raw live stream or raw live frames | Live frames exist in memory only until redacted. |

## 2. Human-in-the-loop rules

1. Every incident ends in `awaiting_human_review` or `analysis_incomplete`. Nothing auto-acknowledges or auto-dismisses.
2. Review priority is labeled "Review priority" everywhere, never "risk", "threat", or "severity".
3. The incident view shows next to every priority: "Priority reflects configured site rules. It does not indicate intent."
4. Operators can acknowledge, dismiss (with a reason), and annotate. These actions are append-only.
5. Human decisions are visually distinct from observations and AI interpretations (see [ARCHITECTURE.md](../technical/ARCHITECTURE.md), section 10.4).
6. Alerts are messages to the operator. Acknowledging an alert is a recorded human decision. The system takes no action beyond showing the alert and, if configured, posting one message to the operator's own webhook.
7. A verification verdict of `confirmed` means an automated check agreed with the detector. It never means that a situation is confirmed. The UI says "Automated check: confirmed" and keeps the human decision control next to it.

## 3. Explainability requirements

Every incident must show:

- Original video timestamps for each event, plus camera time for live runs.
- The event records that make up the incident.
- Evidence frames with the tracked box annotated (redacted).
- The configured rules that were triggered, with threshold and measured value.
- Each agent's findings and how they were generated (`deterministic`, `llm`, `vlm`, or `template_fallback`).
- For candidates: the detector, class, confidence, how many frames confirmed it, and the verification result with its description and alternative explanations.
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
| possible firearm-like object (automated check: inconclusive) | armed person, gunman |
| possible bladed object overlapping the box of track #17 | knife-wielding suspect |
| smoke-like region detected | fire confirmed, arson |
| hazard label "radioactive" on a drum | radioactive threat |
| automated check: confirmed, medium confidence | threat confirmed |

### 4.2 Prohibited terms in generated text and UI copy

The grounding validator rejects model output that contains any of these words or their inflections:

`intruder`, `suspect`, `suspicious`, `criminal`, `crime`, `thief`, `theft`, `burglar`, `trespasser`, `trespassing`, `malicious`, `intent`, `intends`, `intention`, `threat`, `threatening`, `dangerous`, `danger`, `loiter`, `loitering`, `lurking`, `illegal`, `unauthorized`, `guilty`, `armed`, `gunman`, `shooter`, `attacker`, `assailant`, `perpetrator`, `terrorist`.

The list lives in `backend/src/llm/prohibited_terms.py` and is shared by tests and by the frontend copy check. Fixed system text that uses a term to negate it (for example "does not indicate intent") is exempt. The words "firearm-like", "bladed", and "blunt" are allowed in candidate labels.

### 4.3 Identity words

Model output is also rejected if it describes identity or personal traits: names, faces, age, gender, ethnicity, clothing used to identify someone, or physical appearance of a person. Verification descriptions describe the object, not the person.

## 5. Privacy by design

Full design: [PRIVACY_REDACTION.md](PRIVACY_REDACTION.md). Summary:

- Faces and license plates are blurred in memory on every sampled frame, before anything is stored, shown, or sent. The local in-memory `general` detector is the only consumer of the raw frame, and it outputs numbers only.
- Redaction is fail-closed.
- Only blurred artifacts exist on disk, in the API, in the live view, and in requests to the vision-language model.
- Faces and plates are not saved as data. Only per-run counts are kept.
- Redaction is not perfect. Small, angled, partly hidden, or reflected faces and plates can be missed. The README states this.
- In simulator mode the upload is replaced by a redacted copy and then deleted; no unredacted video is kept at rest ([PRIVACY_REDACTION.md](PRIVACY_REDACTION.md) section 6.1). The upload is still processed on this machine before it is redacted, so use only footage you are entitled to use and, for people, consented.

## 6. Data handling

### 6.1 What is stored and where

| Data | Location | Retention |
| --- | --- | --- |
| Uploaded video (simulator) | `${DATA_DIR}/sessions/{id}/video/` on the local Docker volume | Until the session is deleted |
| Redacted sampled frames, evidence, crops | `${DATA_DIR}/sessions/{id}/runs/{run_id}/` | Simulator: until the session is deleted. Live: `RETENTION_DAYS` |
| Live raw frames | Memory only | One frame at a time |
| Detections, events, incidents, verifications, alerts, findings, reports, reviews | PostgreSQL volume | Simulator: until the session is deleted. Live: `RETENTION_DAYS` |
| Camera URLs and credentials | Database, encrypted with `MMSS_SECRET_KEY` | Until the source is deleted |
| Text LLM requests | Sent to the configured endpoint. Structured event text only. | Provider policy |
| Vision-language requests | Redacted crops and a fixed prompt. Only when `VLM_ENABLED=true`. | Provider policy. Use a local model to keep pixels on the machine. |
| Logs | Container stdout | Not persisted by MMSS. IDs and counts only. |

The README and the upload screen state where files are stored: "Videos are stored locally on this machine in the MMSS data volume and are never uploaded elsewhere."

### 6.2 Deletion

- `DELETE /api/sessions/{id}` removes all data for that session.
- `DELETE /api/sources/{id}` removes a camera source and its stored credentials.
- Live data older than `RETENTION_DAYS` is deleted by a daily sweep.
- The UI provides delete actions with a confirmation dialog.
- `docker compose down -v` removes all data volumes. The README documents this.

### 6.3 Exposure

- Ports bind to `127.0.0.1` only. No public URLs for videos, frames, or live images.
- Live mode requires `MMSS_ACCESS_TOKEN` and `MMSS_SECRET_KEY`. The access gate is one shared secret for one person on one machine. It does not make internet exposure safe.
- No analytics, telemetry, or third-party scripts in the frontend. Next.js telemetry is disabled.

### 6.4 Data egress

| Destination | What can leave | Condition |
| --- | --- | --- |
| Text LLM | Event types, display times, track numbers, zone names, thresholds, measured values, candidate classes, verification verdicts and descriptions, quality notes | `LLM_ENABLED=true` |
| Vision-language model | Redacted crops of a candidate | `VLM_ENABLED=true`, rate limited |
| Operator webhook | One alert message from a fixed template | `ALERT_WEBHOOK_URL` set |
| Anything else | Nothing | |

Session name, camera ID, location, and zone name are user-entered and are sent to the text LLM when it is enabled. The upload screen says so. With both model flags off and no webhook, nothing leaves the machine.

## 7. Camera authorization and legal notes

MMSS connects only to cameras the operator owns or is authorized to use (PROH-9, [LIVE_SOURCES.md](../technical/LIVE_SOURCES.md)). The source form requires a confirmation, and MMSS stores who confirmed and when.

Laws about video surveillance, signage, consent, retention, and biometric processing differ by country and by site. This project does not give legal advice. Before using MMSS on a real place, check the rules that apply there.

## 8. Sample and demo videos

- Use footage the team recorded with the informed consent of everyone visible, in a location the team is allowed to film, or footage whose license explicitly allows this use.
- Record each video's source, license, and consent status in `sample-videos/README.md`.
- Do not commit videos to the repository unless their license allows redistribution. Otherwise provide download instructions.
- Do not use footage of real security incidents, minors, or people who did not consent.
- Prefer simulated scenarios (team members acting out the scenario) over real surveillance footage.
- For weapon scenarios, use obviously inert props (toy, foam, or a harmless tool) in a controlled, consented setting, or use synthetic and scripted detections. Never stage anything alarming in a public place.

## 9. Reliability safeguards

| Safeguard | Where |
| --- | --- |
| Detector confidence thresholds per class, validated range `[0.05, 0.95]` | Run config |
| Temporal confirmation (k of m frames) before a candidate exists | Perception stage |
| Debounced zone transitions | Zone state machine |
| Track gaps and coverage reported as uncertainty | Vision Analysis Agent |
| Verification results stored with method, model, and alternatives | Verification stage |
| Model output never treated as ground truth | Validators, deterministic priority |
| All agent outputs schema-validated | Orchestrator |
| Deterministic rules kept in separate modules from model code | `events/`, `zones/`, `incidents/`, `perception/`, `alerts/` have no dependency on `llm/` (unit test) |
| Fail-closed redaction | Redactor |
| Processing errors and incomplete investigations recorded | `run.error`, `frames_failed`, `analysis_incomplete` status |
| Rate limits on model calls | Verification client |

## 10. Limitations to communicate

The README and the Devpost write-up should state:

- Detection and tracking make mistakes: missed detections, false detections, and track ID switches.
- Weapon, fire, smoke, and hazard-label detection is much less reliable than person detection, especially at CCTV distances. Toys, tools, phones, steam, and reflections can look like targets.
- Face and plate blurring can miss faces and plates. It reduces risk but does not remove it.
- Zone membership is estimated from a 2D box, not from 3D position.
- A review priority reflects configured rules, not the importance or danger of a situation.
- A verification verdict is another automated opinion and can be wrong.
- MMSS recommends review. It does not dispatch help or take action.
- The system is for local, single-user use and must not be exposed to a network.
- Live use is only for cameras the operator is authorized to use.
