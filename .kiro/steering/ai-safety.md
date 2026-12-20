---
inclusion: always
---

# MMSS AI safety and privacy rules

Full detail: #[[file:documentation/quality/SAFETY_AND_PRIVACY.md]], #[[file:documentation/quality/PRIVACY_REDACTION.md]], and #[[file:documentation/technical/RUNTIME_AGENTS.md]]

MMSS is a decision-support tool. These rules apply to all code, prompts, UI copy, tests, and documentation.

## Never do these

1. Never add face recognition, face matching, face embeddings, face attributes, or stored face crops. Face detection is allowed only inside the redaction stage, only to find where to blur.
2. Never match a track to an identity or a real-world person.
3. Never add cross-video or cross-camera re-identification, or store appearance embeddings.
4. Never present inferred intent, guilt, or threat as an observed fact. Never say a person is armed or dangerous. Weapon outputs are candidates about objects.
5. Never infer demographics (age, gender, ethnicity, and similar).
6. Never let a model invent timestamps, track IDs, event IDs, frame numbers, or evidence. Agents may only cite items in `allowed_references`.
7. Never send unredacted pixels anywhere, and never send any pixels to a text LLM. Only redacted candidate crops may go to the optional vision-language model, and only when `VLM_ENABLED=true`.
8. Never let model text set or change the review priority, a rule result, a timeline, an alert message, or the evidence list. A verification verdict is a structured input to the fixed policy table. It cannot dismiss an incident, create one, or lower a priority below `low`.
9. Never pass unvalidated data between services. Validate with Pydantic (backend) or Zod (frontend).
10. Never add actions that affect other people or third parties: calling emergency services, sirens, door locks, lockdowns, or messages to anyone except the operator's own configured channel.
11. Never search for, scan, enumerate, or connect to cameras the operator does not own or is not authorized to use. Sources are added by hand with an authorization confirmation.
12. Never store, serve, or send a frame whose redaction did not complete. Never store a raw live stream or raw live frames.
13. Never write an image to disk, return one from the API, or send one to a model unless it is a `RedactedFrame`.
14. Never expand MVP scope without updating the spec first.

## Always do these

- Every incident ends in `awaiting_human_review` or `analysis_incomplete`. Nothing auto-acknowledges or auto-dismisses.
- Label every displayed block as **Observed**, **AI interpretation**, **AI interpretation (template)**, or **Human decision**.
- Show next to every priority: "Priority reflects configured site rules. It does not indicate intent."
- Alerts say "Review recommended" and include the automated check result. Their text comes from fixed templates.
- Include the fixed limitations statement in every report.
- Include the uncertainty: "The video does not establish whether the person was authorized to be in the area."
- For candidates, include: "Automated detection of this object class is unreliable at this distance. The video does not establish what the object is."
- Treat faces and plates as data that must be blurred, never as data to keep. Count them, do not store them.
- Bind services to `127.0.0.1`. Keep secrets in environment variables. Never log API keys, tokens, or camera URLs with credentials.
- Show a candidate class as available only if it has measured metrics. Otherwise show it as unavailable.

## Preferred wording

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

UI labels say "Review priority", never "risk", "threat", or "severity".

## Prohibited terms in generated text and UI copy

The grounding validator rejects model output containing any of these words or their inflections:

`intruder`, `suspect`, `suspicious`, `criminal`, `crime`, `thief`, `theft`, `burglar`, `trespasser`, `trespassing`, `malicious`, `intent`, `intends`, `intention`, `threat`, `threatening`, `dangerous`, `danger`, `loiter`, `loitering`, `lurking`, `illegal`, `unauthorized`, `guilty`, `armed`, `gunman`, `shooter`, `attacker`, `assailant`, `perpetrator`, `terrorist`.

The source list lives in `backend/src/llm/prohibited_terms.py`. Fixed system text that negates these words (for example "does not indicate intent") is exempt.

Model output is also rejected if it describes a person's identity or traits: names, faces, age, gender, ethnicity, clothing used to identify someone.

## Sample video rules

Use only footage recorded with the consent of everyone visible, or footage licensed for this use. Record source, license, and consent in `sample-videos/README.md`. Do not commit videos unless their license allows redistribution. For weapon scenarios use obviously inert props in a private, controlled, consented setting, or scripted detections. Never stage anything alarming in public.

## Camera rule

Live mode is for cameras the operator owns or is authorized to use. A camera being reachable from the internet is not permission. If a task seems to need camera discovery or access to someone else's camera, stop and ask.
