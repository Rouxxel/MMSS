# MMSS Development Roadmap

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

- [ ] Feature freeze Nov 30.
- [ ] Demo reliability checklist ([DEMO_SCENARIOS.md](DEMO_SCENARIOS.md) section 5 and 6.4).
- [ ] README: setup, testing, data storage and deletion, limitations, model and video licenses, measured metrics.
- [ ] Repository public, MIT (or AGPL-3.0 if OD-1 option B), license visible, `.kiro/` committed.
- [ ] Kiro write-up: specs, steering, hooks, and skills actually used, with examples.
- [ ] Record and upload the 3-minute demo by Dec 2.
- [ ] Submit on Devpost on Dec 3.
