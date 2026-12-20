# Product Requirements Document (PRD) — Delta: Finish MMSS v1

Status: **approved** by the user (2026-12-20). This is a **delta** on the full product PRD, [`documentation/product/PRD.md`](../product/PRD.md), which still defines the product, its users, its safety rules (no identity, no intent, operator-only alerts, fail-closed redaction), and its functional requirements. This document changes only scope, the definition of done, and the work needed to get there. Inputs: a codebase assessment (2026-12-20), [`IMPLEMENTATION_PLAN_BACKEND.md`](../plans/IMPLEMENTATION_PLAN_BACKEND.md), [`IMPLEMENTATION_PLAN_FRONTEND.md`](../plans/IMPLEMENTATION_PLAN_FRONTEND.md), [`ROADMAP.md`](../product/ROADMAP.md).

## 1. Problem & Goal
MMSS was built for Kiroween 2026 (Devpost deadline 2026-12-04, passed). The backend is complete and tested, but there is no user interface, no CI, a broken Compose configuration, unverified privacy claims, and a specialist-detector track that never started. The goal is to **finish MMSS as a usable product**, maintained by one person, and to fix the problems found by that assessment. "Finished" means anyone can clone the repository, start it with one command, run the warehouse zone demo end to end in a browser, review incidents, alerts and live sources, and trust that the privacy claims are literally true and measured.

## 2. Core User Flows & Features (delta)
- **Working foundation:**
  - `docker compose up` works from a clean clone: one database password, taken from `POSTGRES_PASSWORD` for `db`, `api` and `worker`.
  - CI runs on every push and pull request: backend lint plus tests against a Postgres service, frontend lint, typecheck and tests once the frontend exists.
  - Root `.gitignore` no longer ignores `frontend/lib/`.
  - No dead links to the former fork.
  - `CORS_ORIGINS` is implemented (`CORSMiddleware`, empty means off) as a fallback to the Next.js proxy.
  - A documented one-command local dev setup.
- **Test hygiene:** the default suite passes on a clean machine with only `db-test` running (fix `test_logging.py`), and test-only builders move out of `backend/src`.
- **Frontend (new, everything in `IMPLEMENTATION_PLAN_FRONTEND.md` F0 to F9)** with these adjustments:
  - one owner, so the ownership and "ask the other person" steps fall away;
  - the `web` service is added to `docker-compose.yml` directly;
  - Node version follows the installed LTS line (26.x) unless the dependency spike finds a reason to stay on 24 `(suggested)`;
  - F9 (run comparison view, multiple zones in the editor) is in scope, because the backend already supports both.

  Screens: Overview, Simulations, workspace (upload, player, zone editor, run controls, event timeline, detection overlay, incident strip), Incident Center, investigation and review, candidate legend, verification card, alert banner and Alerts page, Sources, live view, login, Settings.
- **Privacy fix: no unblurred video at rest.**
  - After upload, a preparation step writes a redacted transcode (same redactor, fail-closed) and deletes the original once the transcode is verified (readable, matching frame count and duration).
  - Playback, analysis, re-runs and evidence use only the redacted video. If the transcode fails, the session is marked failed and the original is deleted anyway.
  - Trade-off, accepted: detection then runs on blurred frames. People, vehicle and animal detection depend on bodies and shapes, not faces, but a measured before/after comparison is required.
- **Privacy proof:**
  - A small labeled redaction set recorded by the user with consent (faces and plates at several sizes), giving published face and plate recall.
  - An audit that scans every stored file type (redacted video, frames, evidence, crops, live pre-roll) and fails on an unblurred face or plate.
  - This replaces the open B8.2 and B8.9.
- **Live mode quality:** profile the live pipeline, remove the top bottleneck, and choose defaults so the live view's frame age stays under 2 s on the reference CPU machine `(suggested)`. Record measured processed fps.
- **Footage:** record a consented warehouse demo clip (`demo.mp4`) matching `scenarios/warehouse-demo.json`; confirm or retire `people-walking.mp4` and move the real-footage tests to a clip with provenance.
- **Specialist detection, full model track (M.0 to M.11, B5.12, B5.13):**
  - datasets with licenses that allow training and redistribution of weights;
  - training and evaluation of plate, firearm-like, bladed, blunt, fire, smoke, hazard-label and host-object detectors on a rented or free notebook GPU (no local GPU);
  - model cards and SHA-256 hashes, and `download_weights.py` support;
  - a class is enabled in `config/detector_bank.json` only with published precision, recall and false alarms per hour. Classes without acceptable metrics stay shown as "No weights installed".
- **Documentation reconciliation:**
  - the project task backlog becomes the single task list, and the old implementation plans are marked historical;
  - stale gates and spec gaps are closed or updated;
  - the `.kiro` workflow files that describe the old two-person fork workflow (`fork-workflow.md`, `mmss-team-workflow`) are retired or rewritten for one owner working through branches and PRs;
  - README, ROADMAP and DEMO_SCENARIOS describe the real, finished product.

## 3. Explicit Non-Goals (Out of Scope)
- Devpost submission, the Kiro write-up (`KIRO_WRITEUP.md`), and the 3-minute hackathon video.
- Multi-user accounts, roles, or any deployment beyond `127.0.0.1` on one machine. Internet exposure stays unsupported.
- Cloud hosting or deployment.
- GPU-only runtime features: inference stays CPU-capable; a GPU is used only for training.
- Any change to the safety rules: no identity, face recognition, intent, or emotion inference, no actions toward third parties, no model control over priority.
- Pause and resume of runs (D-9), and a light theme.

## 4. Global Success Criteria
- On a clean clone, `docker compose up --build` starts `db`, `api`, `worker` and `web`; the UI is at `http://127.0.0.1:3000` and the API health check returns 200.
- CI is green on `main`, and every merged PR had green checks.
- The default backend suite passes with zero failures and zero unexplained skips; frontend lint, `tsc --noEmit` and Vitest pass.
- The Playwright core-demo walkthrough (upload, zone, run, incident, review, report) passes with `--repeat-each=10`, with `LLM_ENABLED=false`.
- An automated test proves no unredacted video or frame remains on disk after upload preparation; the stored-file audit reports zero unblurred faces or plates on the demo clip.
- Face recall on the labeled set is measured and published, target 95% or more for faces taller than 40 px in good light. Plate recall is measured and published.
- Every specialist class shown as available has published metrics; every other class shows "No weights installed" (PRD metric: candidate classes shown as available without measured metrics = 0).
- Live view frame age under 2 s on the reference machine with the documented defaults `(suggested)`.
- README quick start works verbatim; no document references the former fork or the hackathon as a live goal.
