---
inclusion: always
---

# MMSS AI safety and privacy rules

Full detail: #[[file:documentation/SAFETY_AND_PRIVACY.md]] and #[[file:documentation/AGENTS.md]]

MMSS is a decision-support tool. These rules apply to all code, prompts, UI copy, tests, and documentation.

## Never do these

1. Never add facial recognition, face embeddings, or face detection for identification.
2. Never match a track to an identity or a real-world person.
3. Never add cross-video or cross-camera re-identification, or store appearance embeddings.
4. Never present inferred intent, guilt, or threat as an observed fact.
5. Never infer demographics (age, gender, ethnicity, and similar).
6. Never let an LLM invent timestamps, track IDs, event IDs, frame numbers, or evidence. Agents may only cite items in `allowed_references`.
7. Never send video frames, images, base64 data, or file paths to an LLM.
8. Never let an LLM set or change the review priority, a rule result, a timeline, or the evidence list.
9. Never pass unvalidated data between services. Validate with Pydantic (backend) or Zod (frontend).
10. Never add autonomous actions (alarms, notifications to third parties, dispatch).
11. Never expand MVP scope without updating the spec first.

## Always do these

- Every incident ends in `awaiting_human_review` or `analysis_incomplete`. Nothing auto-acknowledges or auto-dismisses.
- Label every displayed block as **Observed**, **AI interpretation**, **AI interpretation (template)**, or **Human decision**.
- Show next to every priority: "Priority reflects configured site rules. It does not indicate intent."
- Include the fixed limitations statement in every report.
- Include the uncertainty: "The video does not establish whether the person was authorized to be in the area."
- Bind services to `127.0.0.1`. Keep secrets in environment variables. Never log API keys.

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

UI labels say "Review priority", never "risk", "threat", or "severity".

## Prohibited terms in generated text

The grounding validator rejects LLM output containing any of these words or their inflections:

`intruder`, `suspect`, `suspicious`, `criminal`, `crime`, `thief`, `theft`, `burglar`, `trespasser`, `trespassing`, `malicious`, `intent`, `intends`, `intention`, `threat`, `threatening`, `dangerous`, `danger`, `loiter`, `loitering`, `lurking`, `illegal`, `unauthorized`, `guilty`.

The source list lives in `backend/src/llm/prohibited_terms.py`. Fixed system text that negates these words (for example "does not indicate intent") is exempt.

## Sample video rules

Use only footage recorded with the consent of everyone visible, or footage licensed for this use. Record source, license, and consent in `sample-videos/README.md`. Do not commit videos unless their license allows redistribution.
