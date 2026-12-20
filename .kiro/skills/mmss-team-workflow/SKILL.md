---
name: mmss-team-workflow
description: "How the two MMSS developers work together without clashing. Use when starting or finishing a task, deciding who owns a file, pushing to main, changing a shared contract, asking the other person for a change, updating specs or tasks.md, using Kiro hooks and skills, or collecting notes for the Kiro write-up and Devpost submission."
---

# MMSS team workflow

Two people, one `main` branch, no pull requests. Strict file ownership replaces review. Plans: `documentation/plans/IMPLEMENTATION_PLAN_BACKEND.md` and `documentation/plans/IMPLEMENTATION_PLAN_FRONTEND.md`.

## Ownership (short form)

| Area | Owner |
| --- | --- |
| `backend/**`, `contracts/openapi.json`, `scenarios/`, `sample-videos/README.md` | Backend |
| Root `docker-compose.yml`, `.gitignore`, `backend/.env.example` | Backend |
| `.kiro/steering/*`, `.kiro/specs/mmss-backend/`, backend hooks, backend skills | Backend |
| `documentation/technical/*`, `documentation/quality/TESTING_STRATEGY.md`, `documentation/technical/RUNTIME_AGENTS.md` | Backend |
| `frontend/**` | Frontend |
| `.kiro/specs/mmss-frontend/`, frontend hooks, frontend skills | Frontend |
| Root `README.md`, `documentation/KIRO_WRITEUP.md`, `documentation/product/DEMO_SCENARIOS.md` | Frontend |
| `.kiro/hooks/safety-language-check.json`, `.kiro/skills/mmss-safety-review`, this skill | Shared (tell the other person before editing) |

Skill ownership: backend skills are `mmss-fastapi`, `mmss-pydantic-contracts`, `mmss-database-jobs`, `mmss-video-pipeline`, `mmss-detection-tracking`, `mmss-specialist-detection`, `mmss-redaction-privacy`, `mmss-live-sources-alerts`, `mmss-zones-events`, `mmss-llm-agents`, `mmss-backend-testing`, `mmss-docker-compose`. Frontend skills are `mmss-nextjs-app`, `mmss-api-client`, `mmss-video-overlay`, `mmss-ui-design`, `mmss-live-alerts-ui`, `mmss-frontend-testing`. Shared: `mmss-safety-review`, `mmss-team-workflow`. The model track (`ml/**`) owner is set by PRD OQ-7; until confirmed it is Backend.

Rule: never edit a file you do not own. If you need a change, message the owner with the file, the exact change, and why.

## Starting a task

1. `git pull --rebase`.
2. Open your plan file and find the next unchecked subtask (`B<phase>.<n>` or `F<phase>.<n>`). Read the phase header (goal, demo) and the skills listed for the phase.
3. If the task needs the other side (a real endpoint, a contract field, a Compose change), check the dependency table in the plan. If it is not ready, use mocks (frontend) or fixtures (backend) and move on.
4. Activate the matching skill so the details are in context.
5. `.kiro/steering/learnings.md` is always loaded. Check it before debugging anything that looks like an environment quirk, a library pitfall, or an LLM/VLM provider issue — it may already be explained there.

## Finishing a task

1. Tests for the task pass. Lint and type checks pass (`pylint` and `pytest` on the backend; ESLint, `tsc --noEmit`, `vitest --run` on the frontend).
2. The task's demo step works.
3. Contract changed? See the protocol below.
4. Tick the subtask `[x]` in your plan file in the same commit. When every subtask of a phase is ticked and the phase demo works, tick the phase in the progress table and in your spec `tasks.md`.
5. If the task turned up a non-obvious, reusable gotcha (an environment quirk, a library pitfall, a provider-specific bug), append a short bullet to `.kiro/steering/learnings.md` in the same commit. Skip it if the task went exactly as expected.
6. `git pull --rebase`, then push to `main`.
7. Send a short message if the other person can now use something (for example "B5 is on main, upload and streaming are real").

## Commits

- Small. One subtask each. Prefix with the subtask ID: `B1.4: stream uploads to disk with size cap`, `F2.2: show upload errors by problem type`.
- Stage specific files: `git add path/to/file`. Avoid `git add .`.
- Never commit `.env`, API keys, model weights, or videos (unless the license allows redistribution and the size is reasonable).
- Do not rewrite history on `main`. No force pushes.
- If `git pull --rebase` conflicts, you probably edited a file you do not own. Resolve by keeping the owner's version, then ask them for the change.

## Contract changes

Backend, when you change `backend/src/models/**`:

1. The `contract-sync` hook runs `python scripts/export_openapi.py`. Read the diff of `contracts/openapi.json`.
2. Additive (new optional field, new endpoint): commit the model, the regenerated file, and the DATA_CONTRACTS update together, then tell the frontend.
3. Breaking (removed or renamed field, type change, new required field, removed enum value): message the frontend first, wait for a reply, then push all together.
4. After the M0 freeze (Nov 9): additive only unless both agree.

Frontend, after pulling a change to `contracts/openapi.json`:

1. `npm run gen:api` in `frontend/`.
2. `npm run typecheck`. Fix Zod schemas, fixtures, and components that no longer match.
3. Commit the regenerated `lib/api/schema.ts` with the fixes.

## Milestones

| Milestone | Date | Both check |
| --- | --- | --- |
| M0 Contract | Nov 9 | `contracts/openapi.json` exists; frontend shell runs; steering and specs committed |
| M1 Foundation | Nov 11 | Sessions work end to end; detector spike results recorded |
| M2 Video | Nov 17 | Upload, play, zone, run, events, overlay work with the real API |
| M3 Incidents | Nov 23 | Demo clip produces an incident; investigation and review screens work |
| M4 Product | Nov 29 | Full walkthrough works without workarounds |
| Freeze | Nov 30 | Bug fixes only. Record by Dec 2. Submit by Dec 3. |

At each milestone, run the DEMO_SCENARIOS walkthrough together on one machine.

## Cut list (if behind)

In order: Event Timeline page, Settings page, Markdown download, zone editor (presets only), LLM narratives (templates only). Never cut upload, detection, tracking, events, incidents, findings, evidence, report, human review, deletion. Stretch work starts only after the M3 milestone passes.

## Scope changes

Do not add a feature outside the MVP list without updating the spec first (`.kiro/specs/<side>/requirements.md` and `tasks.md`) and telling the other person.

## Using Kiro on purpose (for the write-up)

Kiroween judges look at how Kiro was used. Only describe features you actually used. As you work, jot one line each time one of these helps, with the task ID:

- Specs: a requirement or task from `.kiro/specs/*` that shaped the code.
- Steering: a rule from `.kiro/steering/*` that changed an outcome (for example blocking a prohibited term).
- Hooks: a hook that caught something (failing tests, a breaking contract diff, a language violation).
- Skills: a skill that made a hard task easier or prevented a mistake.
- Anything else (sub-agents, MCP) only if it was really used.

Keep the notes in your own words and send them to the frontend owner, who writes `documentation/KIRO_WRITEUP.md`. Include a concrete example, such as "the contract-sync hook flagged a renamed field before it reached the frontend".

## Daily rhythm

- Start: pull, read messages, pick the next task.
- During: small commits, push at least at the end of each task.
- End: push, update `tasks.md`, send a two-line status (done, next, blocked).

## Pitfalls

- Editing the other side's file "just this once".
- Pushing a model change without the regenerated `openapi.json`.
- Marking a task done when only the happy path works.
- Letting mocks drift from the real API. Re-check the contract at each milestone.
- Leaving hook failures unread. They are cheap early warnings.
- Rediscovering a gotcha that is already in `.kiro/steering/learnings.md`, or finding one and not writing it down for the next session.

## v0.2 additions

- **Gates:** G1 (Nov 23) core demo 10 identical runs. G2 (Nov 29) per-class and live go/no-go. G3 (Nov 30) freeze. Do not start phase 5 before G1 passes.
- **Decisions to record in chat and in `documentation/README.md`:** OD-1 (detector family and repository license), PRD OQ-7 (model track owner), which camera is used for the live demo.
- **Safety-sensitive changes** (redaction, verification, alerts, sources, prompts, labels) need a `mmss-safety-review` pass before pushing, and a heads-up to the other person.
- **Cameras:** only cameras the team owns or is authorized to use. Tell the other person which camera you will test on.
- **Footage:** record together. Everyone visible agrees. Inert props only. Nothing alarming in public.
- **Spec gaps:** close them in `documentation/README.md` (tick the Closed column) when the failing test passes.
