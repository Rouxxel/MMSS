---
inclusion: always
---

# MMSS product context

Full detail: #[[file:documentation/product/PRD.md]] and #[[file:documentation/product/ROADMAP.md]]

## What MMSS is

MMSS (Multi Model Security System) is a video intelligence system built for the Kiroween 2026 hackathon (Frankenstein category). It analyzes uploaded video in a simulator mode and, in a late phase, live streams from cameras the operator owns or is authorized to use.

1. Every sampled frame is redacted first: faces and license plates are blurred in memory.
2. Local trained detectors find people, animals, vehicles, and (as candidates) firearm-like, bladed, and blunt objects, fire, smoke, and hazard labels with the object they are attached to.
3. Deterministic rules turn tracks and candidates into timestamped events and candidate incidents.
4. For candidates, a second-opinion detector and an optional vision-language model (blurred crops only) check the result.
5. A fixed policy table sets the review priority. The operator gets an alert in the app (optionally one message on their own webhook).
6. Runtime agents explain the sequence and write a report. A human acknowledges, dismisses, or annotates.

MMSS supports human decisions. It never identifies people, never infers intent, never contacts anyone, and never acts on its own.

How detection works (short version): trained neural-network detectors, run by the worker's Python code on every sampled frame, find objects. Language models never look at every frame. See `documentation/technical/DETECTION_PIPELINE.md`.

## Users

| Persona | Needs |
| --- | --- |
| Operator | A short prioritized incident list, alerts, clear evidence, fast acknowledge or dismiss |
| Scenario author | Simple zone drawing, quick re-runs, visible effect of configuration |
| Evaluator (judge) | A coherent end-to-end story with visible agent collaboration and safety limits |

One person plays all roles on one local machine. There are no user accounts. Live mode adds a single shared access token.

## Phases (see the plans for subtasks)

| Phase | Name | Priority |
| --- | --- | --- |
| 0 to 4 | Foundation, sessions and zones, jobs and redaction, detection and incidents, agents and review | Core (Must). Gate G1 on Nov 23. |
| 5 | Specialist detection (weapon-like, fire, smoke, hazard labels, host objects) | Should |
| 6 | Verification and alerts | Should |
| 7 | Live sources | Could |
| 8 | Hardening and delivery | Must |
| 9 | Stretch | Only if ahead |

Do not start phase 5 before gate G1 passes.

## Out of scope (never build)

Face recognition or identity matching, cross-camera re-identification, intent or threat inference about people, actions toward third parties (emergency calls, sirens, locks), camera discovery or scanning, storing raw live video, authentication systems with user accounts, multi-tenant or internet-exposed deployment.

## Success metrics

- Core demo runs end to end 10 times in a row before recording.
- All MVP scenario tests match documented expectations.
- Zero ungrounded model references and zero prohibited terms reach the UI.
- Zero frames stored or served without completed redaction.
- Every candidate class shown as available has measured metrics in the README.
- Opening the app to a reviewed incident takes 3 minutes or less in the demo.

## Deadline

Devpost submission: 2026-12-04, 2:00 PM Pacific Time. Target submission: Dec 3.

## Rule for scope changes

Do not add features outside the plan without first updating the matching spec in `.kiro/specs/` and telling the other team member.
