---
name: mmss-team-workflow
description: "How work on MMSS moves from a task to main. Use when starting or finishing a task, creating a branch, opening a pull request, reading CI results, changing a shared contract, updating specs or plans, using Kiro hooks and skills, or recording a gotcha in learnings."
---

# MMSS workflow

One owner, one `main` branch. Every change reaches `main` through a pull request with green CI. Nobody pushes to `main` directly.

## Where work comes from

Work comes from the task backlog: one task at a time, each with its own target files and acceptance criteria. Do not start work that has no task. If a task turns out bigger than planned, or needs a file it does not list, stop and split it into a new task instead of widening the current one.

`documentation/` holds the original plans (`documentation/plans/`), specs, and the hackathon history. Read them for background; the backlog decides what is done next.

## Starting a task

1. Start from an up-to-date `main` (`git fetch`, then branch from `origin/main`).
2. Create one branch for the task, in its own worktree if other tasks are in flight. Name it after the task, for example `feat/<task-id>-short-name` or `fix/<task-id>-short-name`.
3. Read the task's requirements and acceptance criteria, then activate the matching skill so the details are in context.
4. `.kiro/steering/learnings.md` is always loaded. Check it before debugging anything that looks like an environment quirk, a library pitfall, or an LLM/VLM provider issue; it may already be explained there.

## Finishing a task

1. Tests for the task pass locally. Lint and type checks pass (`pylint` and `pytest` on the backend; ESLint, `tsc --noEmit`, `vitest --run` on the frontend when it exists).
2. The task's acceptance criteria and verification command pass.
3. Contract changed? See the protocol below.
4. If the task turned up a non-obvious, reusable gotcha (an environment quirk, a library pitfall, a provider-specific bug), append a short bullet to `.kiro/steering/learnings.md` in the same pull request. Skip it if the task went exactly as expected.
5. Push the branch and open one pull request for the task. Reference the task's GitHub issue (`Closes #<n>`).
6. Wait for CI (`.github/workflows/ci.yml`). It must be green before merge. A red run is fixed on the same branch, not bypassed.
7. Merge, then delete the branch and its worktree.

## Commits

- Small and focused on the task. Prefix with the type and task ID: `feat(<task-id>): stream uploads to disk with size cap`, `fix(<task-id>): reject empty zone polygons`.
- Stage specific files: `git add path/to/file`. Avoid `git add .`.
- Never commit `.env`, API keys, model weights, or videos (unless the license allows redistribution and the size is reasonable).
- Do not rewrite history on `main`. No force pushes to `main`.

## Contract changes

When you change `backend/src/models/**` or any request or response shape:

1. Regenerate the snapshot: `python scripts/export_openapi.py` in `backend/` (the `contract-sync` hook runs it on save). Read the diff of `contracts/openapi.json`.
2. Commit the model change, the regenerated `contracts/openapi.json`, and the `DATA_CONTRACTS` update in the same pull request. The OpenAPI snapshot test fails otherwise.
3. Breaking changes (removed or renamed field, type change, new required field, removed enum value) must say so in the pull request description, with what a client has to change.
4. Once a frontend exists, the same pull request (or the one right after it) runs `npm run gen:api` in `frontend/`, then `npm run typecheck`, and fixes Zod schemas, fixtures, and components that no longer match.

## Scope changes

Do not add a feature outside the MVP list without updating the spec first (`.kiro/specs/<side>/requirements.md` and `tasks.md`) and adding a task for it.

## Safety-sensitive changes

Changes to redaction, verification, alerts, sources, prompts, or labels need a `mmss-safety-review` pass before the pull request is opened. Only use cameras you own or are authorized to use, and footage where everyone visible agrees.

## Pitfalls

- Pushing straight to `main`, or merging with CI red or still running.
- Bundling several tasks into one branch or pull request.
- Pushing a model change without the regenerated `contracts/openapi.json`.
- Marking a task done when only the happy path works.
- Letting mocks drift from the real API. Re-check the contract when a milestone closes.
- Leaving hook failures unread. They are cheap early warnings.
- Rediscovering a gotcha that is already in `.kiro/steering/learnings.md`, or finding one and not writing it down for the next session.
