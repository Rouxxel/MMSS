# MMSS Detection Pipeline and Escalation

| Field | Value |
| --- | --- |
| Document version | 0.2 (draft) |
| Last updated | 2026-11-07 |
| Related | [ARCHITECTURE.md](ARCHITECTURE.md), [DATA_CONTRACTS.md](DATA_CONTRACTS.md), [PRIVACY_REDACTION.md](../quality/PRIVACY_REDACTION.md), [LIVE_SOURCES.md](LIVE_SOURCES.md), [RUNTIME_AGENTS.md](RUNTIME_AGENTS.md), [SAFETY_AND_PRIVACY.md](../quality/SAFETY_AND_PRIVACY.md) |

This document explains how MMSS finds objects in video, what runs on every frame, what runs only on suspicious frames, and where the language models fit. It replaces the earlier idea that a single detector feeds a single rule.

---

## 1. The short answer

| Question | Answer |
| --- | --- |
| What looks at every frame? | Trained neural networks called detectors. A Python program in the worker loads them and calls them on each sampled frame. |
| Is that a "script with YOLO"? | Yes, in spirit. YOLO is one family of detector networks. The script is the pipeline code around the model. MMSS uses the same pattern with other detector families (section 9). |
| Does the OpenAI model look at every frame? | No. A language model on every frame would be slow, costly, and a privacy risk. |
| What does the language model do? | It looks at a few frames only when a detector has raised a candidate, and only after faces and plates were blurred. It describes and double-checks the candidate. A separate text-only model writes the explanations. |
| Who decides priority and alerts? | Deterministic code (a documented policy table). Models supply inputs. They do not set the outcome. |
| Who decides an incident is real? | A human operator. The system reports candidates with their evidence and uncertainty. |

## 2. The cascade

Each stage is cheaper and broader than the next one. Only a small share of frames reach the expensive stages.

```mermaid
flowchart TD
    S[Frame source<br/>uploaded file or authorized live camera] --> D[Decode and sample]
    D --> R[Redactor<br/>blur faces and plates, fail-closed]
    R -->|RedactedFrame only| B[Detector bank<br/>local trained models]
    B --> T[Track per group<br/>temporal confirmation]
    T --> A[Association<br/>hazard label to host object<br/>weapon-like object overlap]
    A --> E[Events and incident rules]
    E -->|incident opened| V[Verification, fast path<br/>second-opinion detector<br/>optional vision-language model]
    V --> AL[Alert dispatcher<br/>in-app, optional webhook]
    E -->|sequence closed| I[Investigation, full path<br/>Vision, Behavior, Risk, Investigator]
    AL --> H[Human review]
    I --> H
```

| Level | Stage | Technology | Runs | Sees pixels |
| --- | --- | --- | --- | --- |
| 0 | Decode and sample | OpenCV | every sampled frame | raw frame, in memory only |
| 1 | Redaction | face detector (YuNet) and plate detector, pixelation | every sampled frame | raw frame, in memory only |
| 2 | Detection | detector bank (section 3) | every sampled frame, or on a schedule | redacted frame. Exception: the `general` adapter reads the raw frame in memory once, because the redactor needs its vehicle boxes. Its output is numbers only. |
| 3 | Tracking and confirmation | ByteTrack, k-of-m rule | every sampled frame | boxes only |
| 4 | Association and rules | plain Python | every sampled frame | boxes only |
| 5 | Second-opinion detector | larger detector on a full-resolution crop | for a new candidate; for a zone incident once, on the entry frame (display only, never feeds priority) | redacted crop |
| 6 | Vision-language verification | multimodal model, optional | only for a new candidate, rate limited | redacted crop |
| 7 | Assessment and report | text LLM, optional | once per incident | no pixels |
| 8 | Alert | templates and dispatcher | on incident open and on verification result | no pixels |

Levels 0 to 4 are plain, repeatable code. Levels 5 and 6 are optional and can be turned off. The product must still produce incidents, alerts, and reports with both off.

## 3. The detector bank

A detector bank is a list of detector adapters. Each adapter declares which object groups it produces, how often it runs, and its confidence thresholds. All adapters implement one `Detector` protocol, so models can be swapped without touching the pipeline.

| Adapter | Produces groups | Source | Schedule (default) |
| --- | --- | --- | --- |
| `general` | `person`, `animal`, `vehicle`, plus COCO `knife` and `baseball bat` as low-trust candidates | RF-DETR base model pretrained on COCO | every sampled frame |
| `weapons` | `firearm_candidate`, `bladed_candidate`, `blunt_candidate` | RF-DETR fine-tuned by the team | every sampled frame, optionally on person crops |
| `hazards` | `fire`, `smoke` | RF-DETR fine-tuned by the team | every 2nd sampled frame |
| `signs` | `hazard_label`, `hazard_host` | RF-DETR fine-tuned by the team | about every 5 seconds (signs rarely move) |

Rules for the bank:

- The `general` adapter runs first, on the raw frame in memory, and shares its boxes with the redactor (vehicle boxes for the plate fallback) and with the rest of the pipeline. This avoids running the same model twice. Every other adapter, and everything that stores, serves, or sends pixels, uses the `RedactedFrame`.
- Adapters that are not available (no weights) are reported as unavailable by `GET /api/detectors`. The run still works with the others. The UI shows which groups are active.
- Outputs from all adapters are merged with class-wise non-maximum suppression, so a knife found by two adapters is one detection.
- Every detection carries `object_group`, `class_name`, `confidence`, box, and the adapter name.
- Faces and license plates are not part of the bank. They belong to the redactor and are never saved as detections.

### 3.1 What is pretrained and what needs training

| Group | Covered by the pretrained COCO model | Needs training |
| --- | --- | --- |
| person | yes | no |
| animal | yes for bird, cat, dog, horse, sheep, cow, elephant, bear, zebra, giraffe | optional, for others |
| vehicle | yes for car, truck, bus, motorcycle, bicycle | no |
| bladed object | weak: COCO has `knife`, mostly table knives, poor at CCTV distance | yes |
| blunt object | weak: COCO has `baseball bat` | yes (clubs, hammers, crowbars) |
| firearm | no | yes |
| fire and smoke | no | yes |
| hazard labels | no | yes |
| hazard host objects | partly (vehicles) | yes (drums, cylinders, cabinets, containers, tanks, doors) |
| license plate (redactor) | no | yes, or use the fallback in PRIVACY_REDACTION |
| face (redactor) | no (separate model) | no |

Plain consequence: person, animal, and vehicle detection work on day one. Everything involving weapons, fire, smoke, and hazard signs depends on datasets and training time. That is the biggest schedule risk in the project.

### 3.2 Training plan for the specialist models

1. Source datasets. For each one record name, link, license, class list, image count, and whether derived weights may be redistributed. Keep the table in `ml/datasets/MANIFEST.md`.
2. Reject datasets whose license forbids this use or whose terms are unclear. Prefer sources with open licenses (for example CC BY).
3. Map each dataset's classes onto the MMSS class registry (section 4). Merge synonyms. Drop classes you do not need.
4. Convert to COCO or YOLO format. RF-DETR detects the format from the folder layout when you pass the dataset directory to its training call. Check the training documentation for the exact parameters.
5. Train on a GPU (a free notebook GPU or a rented one). CPU training is not practical. Start with the Nano or Small variant.
6. Evaluate on images the model never saw, ideally from CCTV-like viewpoints. Record precision and recall per class at the chosen threshold, and false alarms per hour on the team's own negative clips.
7. Publish weights and a model card (training data list with licenses, metrics, known failures) to a place the Docker build can download from, with a SHA-256 hash.
8. Ship nothing you cannot explain. If a model is weak, leave its group disabled and say so in the UI and README.

Fallback if training cannot be finished in time: keep the group disabled, or use a zero-shot text-conditioned detector (for example OWLv2) only as the second-opinion stage on candidates. Zero-shot detectors are too slow to run on every frame on a CPU. Check the model card license before use.

## 4. Class registry

One registry maps groups to allowed class names. The contract validates against it. Adding a class means editing the registry and the contract together.

| Group | Allowed `class_name` values |
| --- | --- |
| `person` | `person` |
| `animal` | `bird`, `cat`, `dog`, `horse`, `sheep`, `cow`, `elephant`, `bear`, `zebra`, `giraffe`, `other_animal` |
| `vehicle` | `car`, `truck`, `bus`, `motorcycle`, `bicycle` |
| `firearm_candidate` | `handgun`, `long_gun` |
| `bladed_candidate` | `knife`, `other_blade` |
| `blunt_candidate` | `bat`, `club`, `hammer`, `crowbar` |
| `fire` | `flame` |
| `smoke` | `smoke` |
| `hazard_label` | `flammable`, `oxidizer`, `explosive`, `toxic`, `corrosive`, `radioactive`, `biohazard`, `compressed_gas`, `health_hazard`, `environmental_hazard`, `generic_warning` |
| `hazard_host` | `drum`, `gas_cylinder`, `cabinet`, `container`, `tank`, `door`, `vehicle` |

The names `*_candidate` are deliberate. The contract itself says the output is a candidate, not a finding about a person.

## 5. Tracking and temporal confirmation

- One tracker instance per group, created per run. Moving groups (person, animal, vehicle, candidates) use ByteTrack. Static groups (`hazard_label`, `hazard_host`) are deduplicated by box overlap across frames instead.
- A candidate becomes confirmed after `k` of the last `m` sampled frames contain it at or above its class threshold (defaults `k = 3`, `m = 5`). This removes single-frame flickers, which are the main cause of false alerts.
- A confirmed candidate is cleared after it is absent for `clear_after_seconds` (default 3.0).
- Confirmation emits `candidate_detected`. Clearing emits `candidate_cleared`.

## 6. Association

Both associations are spatial facts computed from boxes. Neither is a judgment.

- **Hazard label to host object.** For a hazard label box `H` and host boxes `B_i`, compute the share of `H` inside each `B_i`. The host is the box with the highest share, if that share is at least 0.6. Otherwise the label is reported as not attached. Output: `attached_to` with the host class, box, and confidence. Example: "radioactive label on a drum".
- **Weapon-like object overlap.** If a firearm, bladed, or blunt candidate overlaps a person track's box, the event records `overlaps_track_id`. This is a position fact. Reports say "overlapped the box of anonymous track #17", never "held by" or "carried by".

## 7. Escalation: verification

Verification runs as a separate fast-path job (`verify_incident`) when an incident opens, so alerts do not wait for the video to end. Candidate incidents get stages A and B below. Zone incidents (`restricted_entry`, `prolonged_presence`) get stage A only, on the entry frame of the tracked person, as a display-only sanity check: stage B never runs for them and their verdict never reaches the priority policy (section 7.3).

### 7.1 Stage A: second-opinion detector (local, optional)

Re-run a stronger detector on a full-resolution crop around the candidate (padded 50%). If the stronger model agrees with the original class above a threshold, the result is `confirmed`. If it finds nothing, `not_confirmed`. Otherwise `inconclusive`. Input is a redacted crop. This stage costs seconds on a CPU and stays on the machine.

### 7.2 Stage B: vision-language verification (optional, off by default)

A multimodal model receives:

- One to three redacted crops of the candidate (long side at most 512 px).
- A fixed text prompt (versioned file) that states the candidate class and asks for a structured answer.

It returns:

```json
{
  "verdict": "confirmed | not_confirmed | inconclusive",
  "object_description": "short neutral description of the object, no description of people",
  "confidence": "low | medium | high",
  "visible_evidence": ["what in the crop supports the verdict"],
  "alternative_explanations": ["common objects that could look like this"]
}
```

Rules:

- Enabled only when `VLM_ENABLED=true`. The operator picks the provider. A local model behind an OpenAI-compatible endpoint keeps pixels on the machine.
- The request carries only `RedactedFrame` crops. Nothing else leaves (see PRIVACY_REDACTION).
- The response is validated: schema with `extra="forbid"`, length limits, prohibited terms, and identity terms (no age, gender, ethnicity, face, or clothing-based identification). A response that fails validation is retried once, then stored as `unavailable`.
- Calls are rate limited (`VLM_MAX_CALLS_PER_MINUTE`) and cached per candidate track for `reverify_interval_seconds` (default 30).
- A timeout stores `unavailable`. The incident continues.
- The verdict is stored as a `Verification` record with provenance `AI interpretation`.

### 7.3 What verification can and cannot do

- For a zone incident the verdict is stored and shown only. P-1 to P-3 in section 8.1 decide from the rule and the measured time, whatever the verdict is. A failed check stores `unavailable`.

- It can move a candidate between the tiers of the policy table below.
- It cannot dismiss an incident, lower it below `low`, or create one by itself.
- A `confirmed` verdict means the automated check agreed with the detector. It does not mean a person is dangerous.

## 8. Policy and alerts

### 8.1 Review priority, policy `policy-v2`

First match wins. Policies P-1 to P-3 are unchanged from `policy-v1`.

| Policy | Condition | Priority |
| --- | --- | --- |
| P-1 | `prolonged_presence` and measured time at least 2 x threshold | high |
| P-2 | `prolonged_presence` and measured time below 2 x threshold | medium |
| P-3 | `restricted_entry` only | low |
| P-4 | `weapon_candidate`, verdict `confirmed`, detector confidence at least 0.5, confirmed by temporal rule | high |
| P-5 | `weapon_candidate`, verdict `unavailable`, `inconclusive`, or not run | medium |
| P-6 | `weapon_candidate`, verdict `not_confirmed` | low |
| P-7 | `fire_or_smoke`, verdict `confirmed` | high |
| P-8 | `fire_or_smoke`, any other verdict | medium |
| P-9 | `hazard_label` of class `radioactive`, `biohazard`, `explosive`, or `toxic` | medium |
| P-10 | `hazard_label` of any other class | low |
| P-11 | `animal_presence` | low |

Evidence quality still never raises or lowers priority.

### 8.2 Alerts

An alert is a message to the operator. It is created when an incident opens with priority medium or higher, and updated when verification finishes.

| Channel | Behavior |
| --- | --- |
| In-app | Banner on every page, entry in the Alerts list, optional sound the operator can switch off. Always on. |
| Webhook | Optional. If `ALERT_WEBHOOK_URL` is set, one JSON POST goes to the operator's own endpoint. Default off. |

Alert text comes from fixed templates, never from a model:

- Urgent: `Review recommended (urgent): {candidate_label} at {camera_id}, {display_time}. Automated check: {verdict_phrase}. Human review required.`
- Notice: `Review recommended: {candidate_label} at {camera_id}, {display_time}. Automated check: {verdict_phrase}.`

Out of scope on purpose: calling emergency services, sounding sirens, locking doors, or notifying anyone other than the operator's configured channel. A person decides what happens next.

## 9. About YOLO

YOLO ("You Only Look Once") is a family of real-time object-detection networks. Your partner is right that many public weapon and fire models are YOLO models.

The catch is the license. The most common implementation (the `ultralytics` package) is AGPL-3.0. Using it means the whole MMSS repository would have to be released under AGPL-3.0. That is allowed for the hackathon (AGPL is OSI-approved), but it replaces the current MIT license and affects anyone who reuses the code. Other YOLO-family implementations exist with other licenses.

| Option | Detector family | Repository license | Notes |
| --- | --- | --- | --- |
| A (current default) | RF-DETR, fine-tuned by the team | MIT | Fewer ready-made weapon and fire weights. More training work. |
| B | Ultralytics YOLO | AGPL-3.0 | Easiest training and many public weights. Whole repo becomes AGPL-3.0. |

Because the pipeline only knows the `Detector` protocol, switching later means replacing one adapter, one dependency, and the LICENSE file. This is open decision OD-1 in [PRD.md](../product/PRD.md).

## 10. Performance budget (CPU)

Targets are unproven until the B2 spike. Planning rules:

- Redaction (face and plate detection) must stay under about 25% of the frame budget. Run it on a downscaled copy and scale boxes up.
- Run `general` every sampled frame. Run the others on their schedules. Do not run every model on every frame.
- Optional person-gated mode for `weapons`: crop each person box (padded), upscale, detect. Cheaper and better for small objects when few people are present.
- Live mode drops frames instead of building a backlog (see LIVE_SOURCES).
- Record milliseconds per frame for each adapter in the benchmark script and publish the table.

## 11. Limitations to state in the UI and README

- Weapon detectors are unreliable at CCTV distances. Toys, tools, phones, umbrellas, and reflections cause false alarms. Real objects are missed.
- Fire and smoke detectors confuse steam, fog, dust, sun glare, and lights.
- Hazard labels need to be large, upright, and facing the camera.
- Face and plate blurring can miss small, angled, or partly hidden faces and plates.
- Verification by a model can be wrong in either direction.
- Nothing here establishes intent, identity, or that anyone is in danger.
