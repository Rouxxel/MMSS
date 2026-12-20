# MMSS Product Requirements Document (PRD)

| Field | Value |
| --- | --- |
| Product | MMSS (Multi Model Security System) |
| Tagline | From seeing objects to understanding situations. |
| Document version | 0.2 (draft) |
| Last updated | 2026-11-07 |
| Source | [mmss_project_blueprint.md](mmss_project_blueprint.md) |
| Hackathon | Kiroween 2026, Frankenstein category |
| Submission deadline | 2026-12-04, 2:00 PM Pacific Time |

Related documents: [ARCHITECTURE.md](../technical/ARCHITECTURE.md), [DETECTION_PIPELINE.md](../technical/DETECTION_PIPELINE.md), [LIVE_SOURCES.md](../technical/LIVE_SOURCES.md), [TECH_STACK.md](../technical/TECH_STACK.md), [DATA_CONTRACTS.md](../technical/DATA_CONTRACTS.md), [API.md](../technical/API.md), [RUNTIME_AGENTS.md](../technical/RUNTIME_AGENTS.md), [SAFETY_AND_PRIVACY.md](../quality/SAFETY_AND_PRIVACY.md), [PRIVACY_REDACTION.md](../quality/PRIVACY_REDACTION.md), [TESTING_STRATEGY.md](../quality/TESTING_STRATEGY.md), [DEMO_SCENARIOS.md](DEMO_SCENARIOS.md), [ROADMAP.md](ROADMAP.md).

---

## 1. Summary

MMSS is a video intelligence system. It analyzes uploaded video in a simulator mode, and live streams from cameras the operator owns or is authorized to use.

Every frame is first stripped of faces and license plates (blurred). Local trained detectors then find people, animals, vehicles, possible weapon-like objects (firearm, bladed, blunt), fire and smoke, and hazard labels with the object they are attached to. Deterministic rules turn detections into timestamped events and candidate incidents, for example a person staying in a restricted zone longer than 30 seconds, or a smoke-like region appearing.

When an incident opens, MMSS runs a second check on the candidate: a larger detector on a full-resolution crop and, if the operator enables it, a vision-language model that looks at the blurred crop only. A fixed policy table turns the result into a review priority. The operator gets an alert in the app (and optionally one message on their own webhook). Specialized runtime agents then explain the sequence and write an evidence-backed report. A human operator acknowledges, dismisses, or annotates the incident.

MMSS supports human decisions. It never identifies people, never infers intent, never calls anyone, and never acts on its own.
## 2. Problem

Surveillance review is manual. Operators watch footage, correlate events across time, find the relevant frames, and write reports by hand. Object detectors produce boxes and counts, but a box does not explain a situation. Whether "a person in a restricted area" matters depends on the sequence of events, the site rules, and the evidence.

MMSS reduces that manual work by:

1. Converting detections into structured, timestamped events.
2. Correlating events into candidate incidents with deterministic rules.
3. Assembling the evidence (timestamps, frames, triggered rules) automatically.
4. Producing a report that keeps observed facts, AI interpretation, uncertainty, and human decisions visibly separate.

## 3. Goals and non-goals

### 3.1 Goals (hackathon MVP)

| ID | Goal |
| --- | --- |
| G1 | Deliver one complete, reliable video-to-incident workflow: upload, configure, analyze, investigate, review. |
| G2 | Make every incident explainable: each claim traces to an event, a rule, or a frame. |
| G3 | Make runs repeatable: the same video and configuration produce the same detections, events, and incidents. |
| G4 | Show that configuration changes the outcome (for example, raising the dwell threshold removes the incident). |
| G5 | Demonstrate Kiro spec-driven development, steering, and hooks as part of building the project. |
| G6 | Protect privacy by default: faces and license plates are blurred before anything is stored, shown, or sent. |
| G7 | Report detections as candidates with confidence, verification status, and alternatives, never as findings about people. |
| G8 | Support live cameras the operator is authorized to use, after the core demo is safe. |

### 3.2 Non-goals

- Face recognition, identity matching, or cross-camera re-identification. Face detection exists only to blur faces.
- Inferring intent, guilt, or "threat level" of a person. Weapon and hazard outputs are candidates about objects.
- Autonomous responses that affect other people: calling emergency services, sirens, door locks, lockdowns, messages to anyone except the operator's own configured channel.
- Finding, scanning, or connecting to cameras the operator does not own or is not authorized to use.
- Storing raw live video or raw live frames.
- Multi-tenant deployment, user accounts, or internet exposure. A single shared access token protects live mode on a local machine.
- Enterprise-scale storage or high availability.
- Claims of detection accuracy beyond what the team measured.
## 4. Users

| Persona | Description | Primary needs |
| --- | --- | --- |
| Operator | Reviews incidents and decides what happens next. | A short prioritized list, clear evidence, fast acknowledge or dismiss. |
| Scenario author | Sets up simulations: uploads video, draws zones, sets thresholds. | Simple zone drawing, quick re-runs, visible effect of configuration. |
| Evaluator | Hackathon judge or stakeholder watching the demo. | A coherent end-to-end story with visible agent collaboration and safety boundaries. |

For the MVP, one person typically plays all three roles on a single local machine. There are no user accounts.

## 5. Product principles

1. **Vision does the frame work; models explain.** Local trained detectors look at every sampled frame. Language models see structured text or, for candidates only, blurred crops. No model sees an unblurred frame.
2. **Deterministic first.** Rules, priorities, and timelines are computed by code. LLMs only write explanations and summaries, and their output is validated.
3. **Observed vs. interpreted vs. decided.** Every piece of displayed information carries its source: pipeline observation, AI interpretation, or human decision.
4. **No invented evidence.** Agents may only reference events, timestamps, tracks, and frames that exist in their input.
5. **Neutral language.** "Anonymous track #17 remained in the configured zone for 43 s", never "an intruder loitered".
6. **Works offline.** With the LLM disabled, MMSS still produces incidents and template-based reports.

## 6. User journeys

### 6.1 Primary journey: investigate prolonged presence

1. The scenario author opens MMSS and creates a simulation session (name, simulated camera ID, location).
2. They upload an MP4. MMSS validates it and shows its metadata (duration, resolution, frame rate).
3. They pause on a frame and draw a polygon for the restricted equipment area. They enable "prolonged presence" with a 30-second threshold.
4. They start analysis. A progress indicator shows the percentage of frames processed.
5. As analysis runs, the event timeline fills with events: track started, zone entry, dwell threshold exceeded, zone exit.
6. The video player shows bounding boxes and anonymous track IDs over the footage.
7. A candidate incident appears in the incident list with status "Analyzing", then "Awaiting human review" and priority "Medium".
8. The operator opens the incident. They see the summary, a chronological timeline, evidence frames, triggered rules, each agent's findings, and uncertainties.
9. The operator acknowledges the incident and adds a note. The decision is recorded with a timestamp.

### 6.2 Secondary journey: change the configuration and re-run

1. The author changes the threshold from 30 s to 60 s and starts a new run on the same session.
2. The new run produces the same zone entry and exit events but no incident.
3. Both runs remain available. The run selector shows which configuration produced which outcome.

### 6.3 Secondary journey: delete data

1. The user deletes a session.
2. MMSS removes the video, extracted frames, events, incidents, reports, and reviews for that session.

### 6.4 Secondary journey: investigate an alert

1. The operator is on any page. A banner appears: "Review recommended: possible bladed object at SIM-CAM-01, 00:19.0. Automated check: inconclusive."
2. They open the incident. They see the redacted evidence frames with the candidate box, the detector, class, confidence, and how many frames confirmed it.
3. They read the verification card: the second-opinion result, the optional model description, and the alternative explanations.
4. They decide. They acknowledge the alert and the incident, or dismiss the incident with a reason such as "detection error".
5. The decision is recorded with a timestamp. Nothing else happens automatically.

### 6.5 Secondary journey: connect a live camera

1. The operator sets the access token and secret key in the environment and starts the stack.
2. They add a camera source: name, stream URL, and the confirmation "I own this camera or I am authorized to monitor it".
3. They test the source and see one blurred preview frame.
4. They create a live session, draw a zone, and start the live run.
5. The live view shows blurred frames with boxes at 2 to 5 frames per second. Events and alerts arrive as they happen.
6. They stop the run. Open incidents are closed and investigated. Live data is deleted after the retention period.

## 7. Functional requirements

Priority uses MoSCoW: **M** = Must (MVP), **S** = Should (MVP if time allows), **C** = Could (stretch), **W** = Won't (this release).

### 7.1 Simulation sessions

| ID | Requirement | Priority |
| --- | --- | --- |
| FR-SES-1 | The user can create a session with a name, simulated camera ID, and location. | M |
| FR-SES-2 | The user can list sessions with status, creation time, and incident count. | M |
| FR-SES-3 | The user can open a session to see its video, configuration, runs, events, and incidents. | M |
| FR-SES-4 | The user can delete a session and all associated files and records. | M |
| FR-SES-5 | A session can hold multiple analysis runs. Each run stores a snapshot of the configuration it used. | M |
| FR-SES-6 | The user can compare the outcomes of two runs side by side. | C |

### 7.2 Video ingestion

| ID | Requirement | Priority |
| --- | --- | --- |
| FR-VID-1 | The user can upload one video per session. MP4 (H.264) is supported. | M |
| FR-VID-2 | The system validates extension, MIME type, file size (default max 500 MB), and duration (default max 10 minutes). | M |
| FR-VID-3 | The system validates that the file decodes by reading at least the first frame with OpenCV. | M |
| FR-VID-4 | Invalid or corrupted files are rejected with a clear error. The session remains usable. | M |
| FR-VID-5 | The system extracts and displays metadata: duration, frame count, frame rate, resolution, codec. | M |
| FR-VID-6 | The browser can play, pause, and seek the uploaded video. | M |
| FR-VID-7 | WebM and MOV inputs are supported via server-side transcoding to H.264 MP4. | C |

### 7.3 Detection and tracking

| ID | Requirement | Priority |
| --- | --- | --- |
| FR-DET-1 | The system samples frames at a configurable rate (default 5 fps, capped at the source frame rate). | M |
| FR-DET-2 | Every sampled frame keeps its frame number and original video timestamp. | M |
| FR-DET-3 | The system detects people using a pretrained detector with a configurable confidence threshold (default 0.40). | M |
| FR-DET-4 | The system assigns anonymous integer track IDs within a run using a multi-object tracker. | M |
| FR-DET-5 | Track IDs are technical labels. They are never linked to identities and are not stable across runs or videos. | M |
| FR-DET-6 | The video player overlays bounding boxes and track IDs synchronized with playback. The overlay can be toggled. | M |
| FR-DET-7 | Vehicle detection. | M (see FR-CLS-1) |
| FR-DET-8 | Animal detection. | M (see FR-CLS-1) |

### 7.4 Zones and rules

| ID | Requirement | Priority |
| --- | --- | --- |
| FR-ZON-1 | The user can draw a polygon zone (3 to 32 points) on a paused video frame. | M |
| FR-ZON-2 | Zone coordinates are stored normalized to the frame (0.0 to 1.0) so they are resolution independent. | M |
| FR-ZON-3 | The system rejects self-intersecting or degenerate polygons. | M |
| FR-ZON-4 | Each zone has rules: "alert on entry" (on/off) and "prolonged presence" (threshold in seconds, or off). | M |
| FR-ZON-5 | If the polygon editor is not ready, the user can load a predefined scenario preset that contains a zone and rules. | M (fallback) |
| FR-ZON-6 | Multiple zones per session. | C |
| FR-ZON-7 | Multiple predefined scenarios selectable from a list. | C |

### 7.5 Events

| ID | Requirement | Priority |
| --- | --- | --- |
| FR-EVT-1 | The system emits structured events: `track_started`, `track_ended`, `zone_entry`, `zone_exit`, `zone_dwell_threshold_exceeded`. | M |
| FR-EVT-2 | Every event includes run ID, sequence number, video timestamp, frame number, track ID, object class, and confidence. Zone events include the zone ID. | M |
| FR-EVT-3 | Zone entry and exit are debounced: a state change needs at least 2 consecutive sampled frames (configurable). | M |
| FR-EVT-4 | The dwell event is emitted at most once per stay (one entry to its matching exit). | M |
| FR-EVT-5 | The UI shows a chronological event feed that updates while analysis runs. Clicking an event seeks the video to its timestamp. | M |
| FR-EVT-6 | The event feed can be filtered by event type, track, and zone. | S |

### 7.6 Incidents and agent analysis

| ID | Requirement | Priority |
| --- | --- | --- |
| FR-INC-1 | The system opens a candidate incident when a rule fires (dwell threshold exceeded, or entry when "alert on entry" is on). | M |
| FR-INC-2 | The system does not create duplicate incidents for the same run, track, zone, rule, and stay. | M |
| FR-INC-3 | When the incident's sequence closes (track exits, track is lost, or video ends), the orchestrator runs the agent workflow. | M |
| FR-INC-4 | The agent workflow runs Vision Analysis, Behavior Analysis, Safety and Risk Assessment, and Incident Investigator in that order. See [RUNTIME_AGENTS.md](../technical/RUNTIME_AGENTS.md). | M |
| FR-INC-5 | The review priority (`low`, `medium`, `high`) is computed by a documented deterministic policy, not by an LLM. | M |
| FR-INC-6 | All agent outputs are validated against schemas and against the input (grounding). Invalid LLM output falls back to a template. | M |
| FR-INC-7 | If any agent fails, the incident is still shown with status `analysis_incomplete` and the partial findings. | M |
| FR-INC-8 | The UI shows each agent's status and findings as the workflow progresses. | M |

### 7.7 Investigation and reports

| ID | Requirement | Priority |
| --- | --- | --- |
| FR-INV-1 | The incident view shows the summary, timeline, evidence frames, event records, triggered rules, agent findings, uncertainties, and review history. | M |
| FR-INV-2 | Evidence frames include at least the entry frame, the threshold frame, and the exit or last-seen frame, each with the tracked box annotated. | M |
| FR-INV-3 | Clicking an evidence frame or timeline entry seeks the video to that timestamp. | M |
| FR-INV-4 | The system generates a structured incident report (JSON) and renders it in the UI. | M |
| FR-INV-5 | Every report contains a fixed limitations statement (see [SAFETY_AND_PRIVACY.md](../quality/SAFETY_AND_PRIVACY.md)). | M |
| FR-INV-6 | The user can download the report as Markdown. | S |
| FR-INV-7 | PDF export. | C |

### 7.8 Human review

| ID | Requirement | Priority |
| --- | --- | --- |
| FR-REV-1 | The operator can acknowledge, dismiss, or annotate an incident. | M |
| FR-REV-2 | Dismiss requires a reason (free text or a preset such as "authorized activity" or "detection error"). | M |
| FR-REV-3 | Review actions are append-only and record the action, note, reviewer name, and time. | M |
| FR-REV-4 | Human decisions are visually distinct from observations and AI interpretations. | M |

### 7.9 Dashboard

| ID | Requirement | Priority |
| --- | --- | --- |
| FR-DSH-1 | Navigation: Overview, Simulations, Incident Center, Event Timeline, Settings. | M |
| FR-DSH-2 | Overview shows totals (sessions, videos processed, events, incidents awaiting review), recent activity, and active processing. | M |
| FR-DSH-3 | Incident Center lists incidents with title, priority, video timestamp, simulated camera, status, and a short explanation. It can be filtered by status and priority. | M |
| FR-DSH-4 | Settings shows read-only system information: LLM enabled or disabled, model name, detector model, default thresholds. | S |
| FR-DSH-5 | Dark, video-first visual design as described in the blueprint, section 9.5. | M |

### 7.10 Analysis control

| ID | Requirement | Priority |
| --- | --- | --- |
| FR-RUN-1 | The user can start an analysis run. Only one run per session can be active at a time. | M |
| FR-RUN-2 | The user can cancel an active run. A cancelled run keeps the events produced so far and is marked `cancelled`. | M |
| FR-RUN-3 | "Reset" means starting a new run. Earlier runs are kept until deleted. | M |
| FR-RUN-4 | Pause and resume of an active run. | C |

### 7.11 Privacy redaction

| ID | Requirement | Priority |
| --- | --- | --- |
| FR-PRV-1 | Every sampled frame has faces and license plates blurred before it is stored, shown, or sent anywhere. The local in-memory `general` detector may read the raw frame; it outputs boxes only. | M |
| FR-PRV-2 | Redaction is fail-closed. A frame that is not redacted is dropped and counted. | M |
| FR-PRV-3 | Faces and plates are never stored as detections, events, or crops. Only per-run counts are kept. | M |
| FR-PRV-4 | If the plate model is unavailable, the lower band of vehicle boxes is blurred instead. | M |
| FR-PRV-5 | The run record shows redaction statistics (frames redacted, dropped, counts of blurred regions). | S |
| FR-PRV-6 | A redaction recall report on the team's labeled set is published in the README. | S |

### 7.12 Object classes

| ID | Requirement | Priority |
| --- | --- | --- |
| FR-CLS-1 | The system detects people, animals (COCO animal classes), and vehicles. | M |
| FR-CLS-2 | The system detects possible firearm-like, bladed, and blunt objects as candidates with class, confidence, and the number of confirming frames. | S |
| FR-CLS-3 | The system detects fire-like and smoke-like regions as candidates. | S |
| FR-CLS-4 | The system detects hazard labels (flammable, oxidizer, explosive, toxic, corrosive, radioactive, biohazard, compressed gas, health hazard, environmental hazard, generic warning). | S |
| FR-CLS-5 | A hazard label is linked to the object it is attached to (drum, gas cylinder, cabinet, container, tank, door, vehicle) when it lies at least 60% inside that object's box. | S |
| FR-CLS-6 | A candidate needs k of m sampled frames before it exists (defaults 3 of 5), to remove flicker. | M |
| FR-CLS-7 | A detector whose weights are not installed is shown as unavailable. The rest of the system keeps working. | M |
| FR-CLS-8 | Weapon-like candidates record whether their box overlaps a person track. Reports describe this as a position fact only. | S |
| FR-CLS-9 | The operator can choose which detector adapters and which groups are active for a run. | S |

### 7.13 Verification and alerts

| ID | Requirement | Priority |
| --- | --- | --- |
| FR-VER-1 | When a candidate incident opens, a second-opinion detector checks a full-resolution redacted crop and stores a verdict. | S |
| FR-VER-2 | If enabled by the operator, a vision-language model checks up to three redacted crops and returns a validated, structured description and verdict. Default off. | S |
| FR-VER-3 | Verification output is validated (schema, length, prohibited and identity terms). Failure stores `unavailable` and the incident continues. | S |
| FR-VER-4 | A verdict can move a candidate between tiers of the priority policy. It cannot dismiss an incident or create one. | S |
| FR-VER-5 | VLM calls are rate limited and cached per candidate. | S |
| FR-ALR-1 | The system creates an in-app alert when an incident opens with priority medium or higher, and updates it when verification finishes. | S |
| FR-ALR-2 | Alert text comes from fixed templates and says "Review recommended" with the automated check result. | S |
| FR-ALR-3 | An alert banner is visible on every page, with an optional sound the operator can turn off. | S |
| FR-ALR-4 | The operator can acknowledge an alert. Acknowledgment is recorded as a human decision. | S |
| FR-ALR-5 | If `ALERT_WEBHOOK_URL` is set, one fixed-template message is posted to it. Default off. | C |
| FR-ALR-6 | No alert triggers any action toward third parties. | M |

### 7.14 Live sources

| ID | Requirement | Priority |
| --- | --- | --- |
| FR-LIV-1 | The operator can add an RTSP or MJPEG camera source by hand, with an authorization confirmation. | C |
| FR-LIV-2 | Credentials are encrypted at rest and never returned by the API or logged. | C |
| FR-LIV-3 | The operator can test a source and see one redacted preview frame. | C |
| FR-LIV-4 | The operator can start and stop a live run. The pipeline analyzes the latest frame at each sampling tick and drops frames instead of building a backlog. | C |
| FR-LIV-5 | The live view shows the latest redacted, annotated frame. The browser never receives the raw stream. | C |
| FR-LIV-6 | Source health (`connecting`, `online`, `degraded`, `offline`) is shown. The reader reconnects with backoff. | C |
| FR-LIV-7 | Live data is deleted after `RETENTION_DAYS` (default 7). Raw live frames are never stored. | C |
| FR-LIV-8 | Live mode requires an access token and a secret key to be configured. | C |
| FR-LIV-9 | The system has no camera discovery, scanning, or public camera lists. | M |

## 8. Non-functional requirements

| ID | Category | Requirement |
| --- | --- | --- |
| NFR-1 | Performance | A 2-minute 1080p clip at 5 fps sampling finishes frame processing in 4 minutes or less on the demo laptop CPU. This target must be validated in the Phase 1 performance spike and adjusted (see [ROADMAP.md](ROADMAP.md)). |
| NFR-2 | Performance | The agent workflow for one incident completes in 30 seconds or less with the LLM enabled, and 2 seconds or less with it disabled. |
| NFR-3 | Responsiveness | API requests other than upload respond in 500 ms or less while analysis runs, because analysis runs in a separate worker process. |
| NFR-4 | Repeatability | With the same video, configuration, model weights, and hardware, two runs produce identical detections, tracks, events, incidents, and priorities. LLM-written text may differ. |
| NFR-5 | Reliability | Worker crashes mark the run `failed` with an error message. They never leave a run stuck in `processing` after a restart. |
| NFR-6 | Reliability | All data crossing a component boundary is validated with Pydantic (backend) or generated types plus Zod (frontend). |
| NFR-7 | Privacy | Faces and plates are blurred before storage, display, or egress. Raw live frames exist in memory only. Only structured text goes to the text LLM. Only blurred candidate crops go to the optional vision-language model. With both models off and no webhook, nothing leaves the machine. |
| NFR-8 | Security | The stack binds to localhost by default. Live mode requires an access token (cookie session) and a secret key for camera credentials. Secrets come from environment variables only. The stack must not be exposed to a network. |
| NFR-9 | Portability | `docker compose up` starts the whole system on Windows (Docker Desktop with WSL2), macOS, and Linux without a GPU. |
| NFR-10 | Offline demo | With model weights baked into the image, `LLM_ENABLED=false`, and `VLM_ENABLED=false`, the demo runs with no network access. |
| NFR-11 | Accessibility | Status and priority are shown with text labels as well as color. Contrast meets WCAG 2.1 AA for text. |
| NFR-12 | Observability | The API and worker write structured JSON logs that include `session_id`, `run_id`, and `incident_id`. |
| NFR-13 | Privacy performance | Redaction adds at most 25% to the per-frame processing time on the demo laptop (measured in the B2 spike). |
| NFR-14 | Live latency | In live mode, the delay between a frame arriving and its detections appearing is 3 seconds or less at 2 to 5 sampled fps, and never grows without bound (frames are dropped instead). |
| NFR-15 | Alert latency | An alert appears within 10 seconds of a candidate being confirmed, with the VLM off. With the VLM on it appears immediately as unverified and updates when verification finishes (timeout 30 seconds). |
| NFR-16 | Honesty | Every candidate class has measured precision and recall published in the README, or is marked unavailable. |
| NFR-17 | Retention | Live data is deleted after the configured retention period by a daily sweep. |

## 9. Success metrics

| Metric | Target |
| --- | --- |
| Demo scenario (warehouse, see [DEMO_SCENARIOS.md](DEMO_SCENARIOS.md)) runs end to end | 10 consecutive successful runs before recording |
| Scenario test suite outcomes match documented expectations | 100% of MVP scenarios |
| LLM outputs that reach the UI with an ungrounded reference (unknown event, track, timestamp, or frame) | 0 |
| Prohibited terms (see [SAFETY_AND_PRIVACY.md](../quality/SAFETY_AND_PRIVACY.md)) in generated reports | 0 |
| Time from opening the app to a reviewed incident in the demo | 3 minutes or less |
| Face recall on the team's labeled redaction set (faces taller than 40 px, good light) | Aim for 95% or more, measured and published |
| Frames stored or served without completed redaction | 0 |
| Alerts that trigger an action toward a third party | 0 |
| Candidate classes shown as available without measured metrics | 0 |

## 10. Scope summary

Work is split into phases so that the core demo is safe before the expansion starts. See [ROADMAP.md](ROADMAP.md) and the implementation plans.

**Core (Must), phases 0 to 4:** sessions, MP4 upload and validation, metadata, playback, frame sampling, face and plate redaction, person, animal, and vehicle detection, anonymous tracking, overlays, one polygon zone with entry and dwell rules (or scenario preset), structured events, deterministic incident rules, agent workflow with a deterministic orchestrator, evidence frames, JSON report, incident center, investigation view, human review, session deletion, Docker Compose.

**Expansion (Should), phases 5 and 6:** weapon-like, fire, smoke, and hazard-label candidates with host objects, policy-v2, second-opinion and optional vision-language verification, in-app alerts, optional webhook.

**Live (Could), phase 7:** camera sources, live runs, redacted live view, retention, access gate.

**Stretch, phase 9:** model-requested verification through a whitelisted tool, run comparison, PDF export, multiple zones and presets, transcoding.

**Out of scope (Won't):** see section 3.2.
## 11. Assumptions and dependencies

- The demo machine is a laptop without a usable GPU inside Docker. All performance targets assume CPU inference.
- Sample videos are recorded by the team with consenting participants, or are licensed for this use (see [SAFETY_AND_PRIVACY.md](../quality/SAFETY_AND_PRIVACY.md)).
- An OpenAI-compatible LLM endpoint is available during development. The demo must also work without it.
- Detector weights are Apache-2.0 licensed RF-DETR checkpoints, downloaded at image build time (see [TECH_STACK.md](../technical/TECH_STACK.md)).

- Specialist detectors (weapons, fire, smoke, hazard labels, plates) depend on datasets and GPU training time that the team must find. Until a detector has measured metrics it stays unavailable.
- The vision-language model, if used, is an OpenAI-compatible multimodal endpoint. A local model keeps pixels on the machine.
- Cameras used in live mode are owned or authorized by the team. The team has at least one such camera, or uses the local RTSP simulator.

## 12. Risks

| Risk | Impact | Mitigation |
| --- | --- | --- |
| CPU inference too slow | Long waits, weak demo | Phase 1 spike; smallest RF-DETR variant; lower sampling rate; downscale frames before inference; pre-process the demo clip as a fallback. |
| Track ID switches during occlusion | Missed or split incidents | Pick demo footage with clear sight lines; tune tracker buffer; record fragmentation as an uncertainty. |
| Variable frame rate video | Wrong timestamps | Use container timestamps when available; transcode demo clips to constant frame rate ahead of time; test timestamp mapping. |
| LLM latency, cost, or outage | Slow or failed agent steps | Timeouts, one retry, template fallback, `LLM_ENABLED=false` demo mode. |
| LLM invents facts or uses loaded language | Safety and credibility | Grounding validator, banned-term check, low temperature, deterministic priority. |
| Browser cannot play the uploaded codec | Broken player | Accept H.264 MP4 only in MVP; clear error message. |
| Scope creep | Incomplete core workflow | Stretch work starts only after the Phase 3 milestone passes. |
| Large Docker images (PyTorch) | Slow setup for judges | CPU-only PyTorch wheels; document expected image size and first-build time. |
| Weapon, fire, and hazard detectors are weak or unavailable | Features advertised but not working | Treat as candidates. Publish measured metrics. Disable groups without metrics. Use second-opinion verification. Keep the zone demo as the guaranteed demo. |
| False weapon alerts cause alarm or harm | Harm to people, loss of trust | No third-party actions. Fixed "Review recommended" wording. Human decision required. Temporal confirmation. Show verification and alternatives. |
| Redaction misses a face or plate | Privacy harm | Fail-closed, padding, hold frames, conservative fallback, measured recall, honest README. Keep live retention short. |
| Misuse: pointing MMSS at cameras without permission | Illegal access, privacy harm | Authorization confirmation, no discovery code, access token, documentation. |
| Scope too large for the remaining time | Incomplete demo | Phase plan with a cut list. Phases 0 to 4 first. Live last. |
| Vision-language provider sees blurred crops | Data egress | Off by default. Local model option. Redacted crops only. Rate limits. Documented. |
| CPU cannot run several detectors per frame | Slow runs, missed live frames | Schedules, person-gated crops, lower sampling, frame dropping in live mode, benchmark first. |

## 13. Open questions

| ID | Question | Proposed default |
| --- | --- | --- |
| OQ-1 | Should reports show wall-clock time? | Show video time (`mm:ss.s`). Optionally show simulated wall-clock time if the session has a `simulated_start_time`. |
| OQ-2 | Should the polygon boundary count as inside? | Yes. Points on the boundary count as inside. |
| OQ-3 | Which point of a bounding box decides zone membership? | Bottom-center of the box (approximate foot position). |
| OQ-4 | Should an incident be opened on entry when "alert on entry" is off? | No. Entry and exit events are still recorded. |
| OQ-5 | Which OpenAI-compatible model is the default? | Decide in Phase 3 based on structured output support and cost. Must support JSON schema or JSON mode. |
| OQ-6 | Which detector family: RF-DETR (MIT repository) or Ultralytics YOLO (repository becomes AGPL-3.0)? | Keep RF-DETR until the team decides. The adapter boundary makes the switch small. See [DETECTION_PIPELINE.md](../technical/DETECTION_PIPELINE.md) section 9. (OD-1) |
| OQ-7 | Who trains the specialist detectors, and on what hardware? | The frontend owner can own the `ml/` track after phase 3, using a free notebook GPU. Needs confirmation. |
| OQ-8 | Which camera will be used for the live demo? | A team-owned IP camera, a phone streaming RTSP, or the local RTSP simulator. |
| OQ-9 | Should the alert webhook be in the demo? | Off by default. Optional. |
