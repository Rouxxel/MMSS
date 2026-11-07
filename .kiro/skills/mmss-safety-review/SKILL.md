---
name: mmss-safety-review
description: "How to review MMSS code, prompts, UI copy, tests, and mock data against the project's AI safety and privacy rules. Use when reviewing a change that touches agents, LLM code, prompts, templates, UI labels, provenance badges, reports, sample data, dependencies, or data egress, or before recording the demo. Covers a checklist, search commands, violating versus compliant examples, and what to do when a rule is broken."
---

# MMSS safety review

Rules: `.kiro/steering/ai-safety.md`. Detail: `documentation/quality/SAFETY_AND_PRIVACY.md`. This skill turns them into a repeatable review. It does not replace judgment, and passing it does not prove the product is safe to deploy. MMSS is a hackathon decision-support simulator.

## When to run

- Any change under `backend/src/agents`, `backend/src/llm`, `backend/src/investigation`, `frontend/features`, `frontend/components`.
- Any new dependency.
- Any new fixture, mock, or sample video.
- Before the demo recording (full pass).

The `safety-language-check` hook does a quick pass on save. Use this for the deeper pass.

## Checklist

### Capabilities (never)

- [ ] No face recognition, matching, embeddings, attributes, or stored face crops. Face detection exists only inside `src/redaction/`, only to find where to blur, and landmarks are discarded.
- [ ] No appearance-based tracker or re-identification (DeepSORT-style). Tracker is ByteTrack.
- [ ] No age, gender, ethnicity, clothing-based identification, or similar inference.
- [ ] No intent, guilt, or threat inference. No "threat level".
- [ ] Weapon-like outputs are candidates (`*_candidate` groups) about objects. No statement that a person is armed, dangerous, or a threat. Classes appear in the UI only when they have measured metrics.
- [ ] No action toward third parties: emergency calls, sirens, locks, lockdowns, messages to anyone but the operator. The only outbound messages are the optional operator webhook (fixed template) and the optional model calls.
- [ ] Outbound calls are limited to: the text LLM (structured text), the vision-language model (redacted crops, `VLM_ENABLED`), and the operator webhook (`ALERT_WEBHOOK_URL`). Each is off unless configured.

### LLM boundary

- [ ] Text-agent contexts contain structured values only: no bytes, base64, file paths, or image URLs. Only the vision client handles pixels, and only `RedactedFrame` crops.
- [ ] Every function that writes, serves, or sends an image calls `require_redacted`. No raw frame sits in a queue, cache, log, or temp file.
- [ ] Redaction is fail-closed and cannot be disabled.
- [ ] Alert messages and incident titles come from fixed templates. Priority comes from `priority_for`.
- [ ] A verification verdict cannot dismiss or create an incident or lower a priority below `low`.
- [ ] Sources require the authorization confirmation. No code discovers, scans, or lists cameras. Camera URLs are encrypted, masked, and never logged.
- [ ] User-entered text (session, location, zone name) is passed as data in the user message, never in the system prompt.
- [ ] Priority, rule results, timeline, evidence, and incident title come from code.
- [ ] Every LLM response goes through schema validation and the grounding validator before storage.
- [ ] Failure falls back to a template and records `fallback_reason`.
- [ ] The key is read from the environment and is not logged or returned by `/api/system`.

### Language

- [ ] No prohibited term in templates, prompts, UI strings, mock data, fixtures, test names that render to users, or docs examples.
- [ ] Allowed exception: fixed sentences that negate a term (for example "does not indicate intent").
- [ ] Priority is labeled "Review priority". Never risk, threat, or severity.
- [ ] Tracks are "anonymous track #N".

### Provenance and human review

- [ ] Every block is labeled Observed, AI interpretation, AI interpretation (template), or Human decision, derived from data.
- [ ] Nothing auto-acknowledges or auto-dismisses. Incidents end in `awaiting_human_review` or `analysis_incomplete`.
- [ ] Reviews are append-only.
- [ ] The priority disclaimer and the authorization uncertainty are visible on the incident view.
- [ ] Every report has the fixed limitations text.

### Data and privacy

- [ ] Ports bind to `127.0.0.1`.
- [ ] Videos and frames stay on the local volume. No public URL for media.
- [ ] Deleting a session removes rows and files. A test proves it.
- [ ] No analytics, telemetry, third-party scripts, CDN assets, or remote fonts. `NEXT_TELEMETRY_DISABLED=1` is set.
- [ ] Logs hold IDs and counts, never frame data, prompts at INFO, or keys.

### Dependencies and licensing

- [ ] No `ultralytics` (AGPL-3.0) unless decision OD-1 chose AGPL-3.0 and the LICENSE file was changed. No `rfdetr[plus]` models.
- [ ] No face or re-identification packages.
- [ ] Model weights and their licenses are recorded in `backend/MODEL_LICENSES.md`.
- [ ] Sample videos: source, license, and consent recorded in `sample-videos/README.md`. No minors, no real incidents, no unconsented people. Not committed unless the license allows redistribution.

## Search commands

Run from the repo root (PowerShell). The pattern is the prohibited list; `-w` keeps whole words.

```text
rg -n -i -w "intruder|suspect|suspicious|criminal|crime|thief|theft|burglar|trespasser|trespassing|malicious|intent|intends|intention|threat|threatening|dangerous|danger|loiter|loitering|lurking|illegal|unauthorized|guilty|armed|gunman|shooter|attacker|assailant|perpetrator|terrorist" backend/src frontend --glob "!**/prohibited_terms.py" --glob "!**/node_modules/**"
rg -n -i "risk level|severity|threat level" frontend backend/src --glob "!**/node_modules/**"
rg -n -i "face|facial|embedding|reid|re-id|ethnic|gender|age_" backend/src
rg -n -i "ultralytics|deepsort|face_recognition|insightface" backend/requirements*.txt
```

`rg` may not be installed. Use the editor's search with the same patterns or `Select-String -Pattern ... -Path ... -Recurse` instead. Hits for face words inside `backend/src/redaction/` are expected (blurring). Review each hit. A hit in a test that proves rejection, or in a sentence that negates the term, is fine.

## Examples

| Violating | Compliant |
| --- | --- |
| "Suspicious person loitered in the restricted area." | "Anonymous track #17 remained in Restricted equipment area for 43.0 s." |
| "Threat level: high" | "Review priority: High" with the disclaimer |
| "The intruder left at 01:02." | "Track #17 left the zone at 01:02.0." |
| "An unauthorized individual was detected." | "The video does not establish whether the person was authorized to be in the area." |
| "He appears to be wearing a uniform, so he is staff." | Remove. Clothing is not used for identification. |
| Badge: red dot only | Badge: "Review priority: High" with color |
| LLM text sets "priority: high" | Priority comes from `priority_for(...)`; LLM text is ignored for it |
| Prompt: `Zone name: {zone_name}` in the system message | Zone name inside the JSON user payload |

## When something fails

1. Fix the smallest thing: change the string, move the value into data, remove the dependency.
2. Add or extend a test so it cannot return (copy lint test, validator test, import-boundary test).
3. If the fix needs a rule change (new term, new allowed sentence), edit `.kiro/steering/ai-safety.md` and `prohibited_terms.py` in one commit and tell the other person.
4. If a requirement forces a prohibited capability, stop. The spec has to change first (rule: no scope changes without updating the spec).

## Pre-demo pass

- [ ] Run the search commands above with zero unexplained hits.
- [ ] Read the demo incident report and every agent card out loud once. Check tone.
- [ ] Open the app with the network disabled and `LLM_ENABLED=false`. Nothing breaks, nothing leaves the machine.
- [ ] Confirm consent and license notes exist for every clip shown in the video.
- [ ] Check the recording frame by frame for unblurred faces and plates.
- [ ] Confirm the camera in any live scene belongs to the team and everyone visible agreed.
- [ ] Confirm the script says "possible", "candidate", and "review recommended", and never "armed", "threat", or "suspect".
- [ ] Confirm the README lists the limitations from SAFETY_AND_PRIVACY section 8.
