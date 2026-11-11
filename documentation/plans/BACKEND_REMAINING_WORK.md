# Backend: what is left to do

Source: [IMPLEMENTATION_PLAN_BACKEND.md](IMPLEMENTATION_PLAN_BACKEND.md). Status after Phase 9 work (B9.2 and B9.3 done). Every unticked box in the plan is listed here, with what blocks it and who can unblock it.

## Summary

| Group | Open items | Blocked on |
| --- | --- | --- |
| Needs a person, not code | B0.1, B0.20 | You and the partner |
| Needs a model endpoint | B4.9 | An LLM provider (see `ENV_SETUP.md`, kept local) |
| Needs trained weights | B5.12, B5.13 | The model track (`ml/`) |
| Needs real footage or a camera | B7.13, B8.2, B8.9 | Team recordings, a labeled face set |
| Needs a design decision | B9.1 | You |
| Model track, not started | M.1 to M.11 | An owner, a GPU, licensed datasets |

All code that can be written without those inputs is written. The default test run passes (345 tests) and the `slow` real-footage tests pass on the crowd clip.

## 1. Needs a person

- [ ] **B0.1** Pull `main`, read `.kiro/steering/`, the spec and the skills, and confirm the hooks load in the Agent Hooks panel. A manual check in the editor.
- [ ] **B0.20** Tell the partner the contract is frozen as v1.0 (milestone M0). The contract has changed additively since (live, alerts, verification, run comparison), so say so and tell them to run `npm run gen:api`. `contracts/openapi.json` is current.

## 2. Needs a model endpoint

- [ ] **B4.9** Enable the text LLM in the Behavior, Risk and Investigator agents, pick the default model (PRD OQ-5), and evaluate 10 incidents by hand.
  - Done: the LLM layer, validators, retry and template fallback, and `backend/scripts/evaluate_llm.py`.
  - Missing: an OpenAI-compatible endpoint that supports JSON mode, its base URL, key and model name.
  - Then: set `LLM_ENABLED=true` in `backend/.env`, run the evaluation, read the 10 reports for tone, record the chosen model in `TECH_STACK.md`.
  - Nothing else depends on it. With the LLM off, every incident already gets a full template report.

## 3. Needs trained weights (blocked on the model track)

- [ ] **B5.12** For each real specialist adapter (weapons, hazards, signs): obtain weights, run `ml/eval`, record precision, recall and false alarms per hour, and enable the adapter in `config/detector_bank.json` only with metrics.
  - Today the three adapters report "weights not installed" in `/api/detectors`. Only the `general` COCO detector is available.
  - Fire, smoke, hazard labels and firearm-like objects therefore cannot be detected on real footage yet. The logic, rules, policy and alerts are tested with scripted detections.
- [ ] **B5.13** Re-benchmark with all enabled adapters, tune schedules and sampling, record the table. Needs B5.12 first.

## 4. Needs real footage, a camera, or a labeled set

- [ ] **B7.13** (optional, gate G2) Test live mode with a camera the team owns. Everyone in view must agree. The RTSP simulator path already works end to end.
- [ ] **B8.2** Redaction evaluation report on a labeled set, and send the numbers to the frontend owner for the README.
  - Missing: a labeled, consented or licensed face set (task M.9).
  - Done instead: counts on the crowd clip and a guarded `slow` test, in `PRIVACY_REDACTION.md` section 7.1. The 95% recall target there is unverified.
- [ ] **B8.9** Show that no unblurred face or plate exists in any stored file or recording.
  - Not established. The stored-frame scan re-detects pixelated blocks, so it cannot prove absence.
  - A frame-by-frame check of the final demo recording is still required, and no recording exists yet.
  - Uploaded originals in file mode are stored unblurred on purpose; only derived images are redacted.
  - Plates have only the lower-band fallback and no measurement.

### Parts of "done" items that were not done

- **B8.3** The 10 identical runs used the crowd clip, because the warehouse demo clip does not exist. A run with the network physically unplugged was not done (a test proves no non-loopback connection).
- **B8.6** `ARCHITECTURE.md` and `DATA_CONTRACTS.md` were searched for stale statements but not re-read line by line. The plan header still says "Last updated 2026-11-07".
- **B8.8** Not done: the frontend searches of the safety checklist, a real network-off run, and the recording check.
- **B8.5** Cold image build time was not measured. Specialist adapters were not benchmarked (no weights).
- **B7.4 / B7.6** Measured live throughput in Docker was about 0.5 processed frames per second against a 5 fps sampling rate, with the simulator encoder sharing the CPU. A real camera should do better; this was not measured.

## 5. Needs a design decision

- [ ] **B9.1** Model-requested verification (a whitelisted `request_verification` tool for a text agent).
  - Not started on purpose. Candidate incidents are already verified automatically when they open, so a model asking would only repeat that.
  - The one real gap is zone (person) incidents, which have no verification, and the priority policy ignores a verdict for them.
  - Options: (a) drop B9.1; (b) give zone incidents an automatic second-opinion check with the policy unchanged; (c) the original tool design, accepting model-driven action next to the safety rules.
  - Also note: the plan says stretch work comes only after G1 and G2. G1 passed. G2 (go/no-go per specialist class) was never formally decided.

## 6. Model track (`ml/`), not started

Owner is still undecided (PRD OQ-7: suggested frontend, until confirmed the backend owner). Needs a GPU for training (free notebook GPU or rented) and datasets with usable licenses.

- [ ] **M.1** Create `ml/` (datasets manifest template, train, eval, model_cards).
- [ ] **M.2** Find datasets for plates, firearms, bladed objects, blunt objects, fire, smoke, hazard labels and host objects. Record name, link, license, classes, size and whether derived weights may be redistributed. Reject unclear terms.
- [ ] **M.3** Map dataset classes to the class registry. Convert to COCO or YOLO format. Split train, validation, test.
- [ ] **M.4** Train and evaluate the plate detector.
- [ ] **M.5** Train and evaluate the weapons detector on CCTV-like images.
- [ ] **M.6** Train and evaluate the fire and smoke detector.
- [ ] **M.7** Train and evaluate the hazard label and host detector.
- [ ] **M.8** Publish weights and model cards (training data, licenses, metrics, failures) with SHA-256 hashes. Give the backend owner the URLs for `download_weights.py`. Weights are not in the Docker image today beyond Nano and YuNet.
- [ ] **M.9** Build the labeled redaction evaluation set (faces and plates at several sizes) and negative clips for false alarms per hour. Consented or licensed material only. This also unblocks B8.2.
- [ ] **M.10** `ml/eval` scripts that produce the metrics tables used by B5.12 and the README.
- [ ] **M.11** At G2, list which classes have acceptable metrics. Others stay unavailable.

## 7. Plan bookkeeping

- The progress table still shows Phases 4, 5, 8 and 9 unticked. Each has open items above, so that is correct. Phase 4 has only B4.9 open.
- Open question for the team: the warehouse demo clip (`sample-videos/README.md` lists it as not recorded) and the source and license of `people-walking.mp4`, which has no consent or license on record and must not appear in the demo until confirmed.
- Unticked but inapplicable: nothing. Every unticked box is listed above.
