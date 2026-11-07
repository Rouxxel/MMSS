---
inclusion: always
---

# MMSS product context

Full detail: #[[file:documentation/product/PRD.md]]

## What MMSS is

MMSS (Multi Model Security System) is a video intelligence simulator built for the Kiroween 2026 hackathon (Frankenstein category). A user uploads a prerecorded video, draws a restricted zone, sets rules, and runs an analysis.

1. A computer vision pipeline detects and anonymously tracks people.
2. Deterministic rules turn tracks into timestamped events.
3. When a configured condition is met (for example, a track stays in a zone longer than 30 s), MMSS opens a candidate incident.
4. Four runtime agents check the evidence, explain the sequence, assign a review priority from a fixed policy, and write a report.
5. A human operator acknowledges, dismisses, or annotates the incident.

MMSS supports human decisions. It never identifies people, never infers intent, and never acts on its own.

## Users

| Persona | Needs |
| --- | --- |
| Operator | A short prioritized incident list, clear evidence, fast acknowledge or dismiss |
| Scenario author | Simple zone drawing, quick re-runs, visible effect of configuration |
| Evaluator (judge) | A coherent end-to-end story with visible agent collaboration and safety limits |

One person plays all roles on one local machine. There are no user accounts.

## MVP scope (Must)

Sessions, MP4 upload and validation, metadata, playback, frame sampling, person detection, anonymous tracking, overlays, one polygon zone with entry and dwell rules (or a scenario preset), structured events, deterministic incident rules, four-agent workflow with a deterministic orchestrator, evidence frames, JSON report, Incident Center, investigation view, human review, session deletion, Docker Compose.

## Stretch (only after the Phase 3 milestone passes)

Vehicles, animals, multiple zones, multiple presets, abandoned objects, run comparison, PDF export, transcoding, pause and resume, RTSP behind the `VideoSource` interface.

## Out of scope (never build)

Live cameras or RTSP in the MVP, facial recognition, identity matching, cross-camera re-identification, intent or threat inference, autonomous responses, weapon classification, authentication, multi-tenant or internet-exposed deployment.

## Success metrics

- Demo scenario runs end to end 10 times in a row before recording.
- All MVP scenario tests match documented expectations.
- Zero ungrounded LLM references and zero prohibited terms reach the UI.
- Opening the app to a reviewed incident takes 3 minutes or less in the demo.

## Deadline

Devpost submission: 2026-12-04, 2:00 PM Pacific Time. Target submission: Dec 3.

## Rule for scope changes

Do not add features outside the MVP list without first updating the matching spec in `.kiro/specs/` and telling the other team member.
