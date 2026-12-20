# MMSS Development Roadmap

> **Historical document.** The Kiroween hackathon ended on 2026-12-04. Remaining work is tracked in the project task backlog (GitHub issues #1-#78) per [documentation/specs/PRD.md](../specs/PRD.md). This file is kept for history.

| Field | Value |
| --- | --- |
| Document version | 0.2 (draft) |
| Last updated | 2026-11-07 |
| Deadline | 2026-12-04, 2:00 PM Pacific Time (Devpost submission). Target: submit on Dec 3. |
| Related | [PRD.md](PRD.md), [DEMO_SCENARIOS.md](DEMO_SCENARIOS.md), [IMPLEMENTATION_PLAN_BACKEND.md](../plans/IMPLEMENTATION_PLAN_BACKEND.md), [IMPLEMENTATION_PLAN_FRONTEND.md](../plans/IMPLEMENTATION_PLAN_FRONTEND.md) |

Version 0.2 adds privacy redaction, specialist detection, verification, alerts, and live cameras. That is much more than version 0.1, and there are 26 days left. The roadmap protects the core demo first and adds the expansion in separate phases that can each be dropped.

---

## 1. Phases

Both implementation plans use the same phase numbers. Each phase ends with a demo. Checklists live in the plans.

| Phase | Name | Dates | Backend | Frontend | Demo at the end |
| --- | --- | --- | --- | --- | --- |
| 0 | Foundation and contract | Nov 7 to 9 | Repo cleanup, infra, contract skeleton, stubs | Scaffold, theme, shell | Stack starts. Swagger lists every endpoint. Shell runs. |
| 1 | Sessions, video, zones | Nov 10 to 13 | Sessions, upload, streaming, zones, presets | API layer, mocks, sessions, workspace shell, upload, player, zone editor | Create a session, upload, play, draw a zone |
| 2 | Jobs, sampling, redaction | Nov 12 to 16 | Job queue, worker, sampler, face and plate redaction | Run controls and progress | Start a run. Frames are saved, blurred. Progress moves. |
| 3 | Detection, events, incidents | Nov 15 to 20 | General detector, trackers, events, incident rules | Events, overlay, incident strip | Boxes and events on the demo clip. An incident opens. |
| 4 | Agents, reports, review | Nov 19 to 23 | Orchestrator, agents, report, review, text LLM | Incident Center, investigation, review | **Gate G1.** Full zone demo works end to end. |
| 5 | Specialist detection | Nov 24 to 28 | Detector bank, weapons, fire, smoke, hazard labels, hosts, policy-v2 | Class legend, candidate UI, privacy badge | Candidates appear with confidence and host object |
| 6 | Verification and alerts | Nov 26 to 30 | Second opinion, VLM, alert dispatcher, webhook | Verification card, alerts banner and list | Alert appears, operator acknowledges |
| 7 | Live sources | Nov 28 to Dec 1 | Sources, live runs, retention, access gate | Sources page, live view, login | Live view from a camera or the simulator |
| 8 | Hardening and delivery | Nov 30 to Dec 2 | Evaluation, scenarios, docs | E2E, README, write-up, video | Recorded demo and submission package |
| 9 | Stretch | Only if ahead | Model-requested verification, run comparison | Run comparison UI | Optional |

A parallel **model track** (`ml/`) starts on Nov 12: dataset audit, label mapping, GPU training of the specialist detectors, evaluation, model cards. It feeds Phases 5 and 7. Suggested owner: the frontend owner, after Phase 3 of the frontend plan, because the backend plan is heavier. Needs confirmation.

## 2. Gates

| Gate | Date | Question | If no |
| --- | --- | --- | --- |
| G1 Core demo | Nov 23 | Does the zone demo (upload, blurred frames, person tracking, incident, agents, report, review) run 10 times in a row? | Stop all expansion work. Fix the core. |
| G2 Expansion go/no-go | Nov 29 | Which specialist classes have measured metrics? Is the VLM path stable? Is live stable on the simulator? | Disable classes without metrics. Skip live on a real camera. |
| G3 Feature freeze | Nov 30 | n/a | Bug fixes and delivery only. |

### 2.1 G2 decision record (formal, 2026-11-24)

G2 was never formally decided on schedule (Nov 29 target). Recording the decision now, made with the facts as they stand, not retroactively changing the gate date:

| G2 question | Answer | Basis |
| --- | --- | --- |
| Which specialist classes have measured metrics? | **None.** Only the `general` COCO detector (person, animal, vehicle) is available and measured. The `weapons`, `hazards` and `signs` adapters report "weights not installed" in `/api/detectors` (task B5.12 blocked on the model track, which has no GPU access and no licensed datasets yet - `ml/` is scaffolded only, M.1 and M.10 done, M.2 to M.9 and M.11 open). | `BACKEND_REMAINING_WORK.md` section 3 and 6. |
| Is the VLM path stable? | **Working but lightly tested.** The second-opinion detector (deterministic, no model) is stable and used in both the candidate and zone-incident verification paths. The VLM (`nvidia/Nemotron-3.5-Super-VL` on Nebius) passed a direct smoke test against a redacted synthetic crop, correctly returning `inconclusive` rather than guessing, and the grounding validator, retry and template-fallback paths are unit tested with `StubVisionClient`, including invalid JSON, prohibited terms, identity terms and timeouts. It has not been run against a real specialist-class candidate end to end, because no specialist adapter has weights yet. | `TECH_STACK.md` section 3.7; `BACKEND_REMAINING_WORK.md` section 2. |
| Is live stable on the simulator? | **Yes, on the simulator only.** The RTSP simulator path works end to end (sources, reader, live run, pre-roll evidence, retention, access gate). A real camera was not tested (task B7.13, needs a team-owned or authorized camera). Measured live throughput in Docker was about 0.5 processed frames per second against a 5 fps sampling target, with the simulator encoder sharing the CPU with the pipeline; a real camera should do better but this was not measured. | `BACKEND_REMAINING_WORK.md` section 4 and "Parts of done items not done". |

**Decision: the "if no" action from the gate table applies.** Weapons, hazards and signs classes stay disabled in `config/detector_bank.json` until B5.12 gives them measured metrics - they are not shown as available to an operator. Live mode ships with the simulator as the demonstrated path; a real-camera demo (B7.13) is optional and does not block delivery. This does not block Phase 6 (verification and alerts) or Phase 7 (live sources) work already done, because both were built and tested against the `general` detector's candidates where applicable and the simulator; it blocks only the specialist detection classes themselves from being presented as working.

No camera search, scan, or connection to a camera the operator does not already own or control was attempted to gather data for this decision or for B7.13 - that is prohibited (PROH-9, `.kiro/steering/ai-safety.md`) regardless of whether a camera is reachable from the internet. B7.13 and B8.2's labeled footage stay open pending the team's own recordings and authorized cameras, not a search for other cameras.
| G4 Recording | Dec 2 | Demo reliability checklist passes | Record the core demo only. |

## 3. Dependencies

```mermaid
flowchart LR
    P0[P0 Foundation] --> P1[P1 Sessions, video, zones]
    P1 --> P2[P2 Jobs, sampling, redaction]
    P2 --> P3[P3 Detection, events, incidents]
    P3 --> P4[P4 Agents, reports, review]
    P4 --> G1{G1 Core demo}
    G1 --> P5[P5 Specialist detection]
    P5 --> P6[P6 Verification and alerts]
    P2 --> P7[P7 Live sources]
    P6 --> P7
    P7 --> P8[P8 Hardening and delivery]
    ML[Model track: datasets, training] --> P5
    ML --> P2
```

Redaction (Phase 2) must exist before any specialist detector, verification crop, or live frame is possible. That order is deliberate.

## 4. Risks that drive the order

| Risk | Why it shapes the plan |
| --- | --- |
| Weapon, fire, smoke, hazard, and plate models do not exist as permissive off-the-shelf weights | Start the model track early. Gate on measured metrics. Keep scripted fallbacks for the demo. |
| CPU cost of several detectors plus redaction | Benchmark in Phase 2 before adding adapters. Use schedules and person-gated crops. |
| Live adds secrets, reconnects, retention, and an access gate | Do it last, test with the simulator first. |
| False weapon alerts | Candidates only, human decision, fixed wording, no third-party actions. |
| Scope creep | Phase gates and the cut list. |

## 5. Cut list

Cut in this order if behind:

1. Phase 9 (stretch).
2. Real-camera live demo (keep the simulator-based live demo).
3. Webhook.
4. Hazard host association (keep labels only).
5. Hazard labels and plates model (use the plate fallback; label as unavailable).
6. Event Timeline page across sessions, Settings page.
7. Markdown download.
8. Vision-language verification (keep the second-opinion detector).
9. Zone editor (presets only).
10. Weapon classes (keep fire and smoke and animals).
11. Text LLM narratives (templates only).

Never cut: upload, redaction, person detection and tracking, events, incident creation, agent findings, evidence frames, report, human review, deletion, the "Review recommended" wording rules, the rule that nothing acts on third parties.

## 6. Delivery checklist (Phase 8)

> **Superseded.** This hackathon submission checklist is no longer tracked. Delivery work for the finished product is tracked in the project task backlog per [documentation/specs/PRD.md](../specs/PRD.md).

- [ ] Feature freeze Nov 30.
- [ ] Demo reliability checklist ([DEMO_SCENARIOS.md](DEMO_SCENARIOS.md) section 5 and 6.4).
- [ ] README: setup, testing, data storage and deletion, limitations, model and video licenses, measured metrics.
- [ ] Repository public, MIT (or AGPL-3.0 if OD-1 option B), license visible, `.kiro/` committed.
- [ ] Kiro write-up: specs, steering, hooks, and skills actually used, with examples.
- [ ] Record and upload the 3-minute demo by Dec 2.
- [ ] Submit on Devpost on Dec 3.
