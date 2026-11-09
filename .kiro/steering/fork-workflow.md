---
inclusion: always
---

# Fork workflow

This repository is a fork. The original (upstream) is `Rouxxel/MMSS`. The fork is `peresramirez/MMSS` (`origin`).

## Rules

1. **Upstream is the source of truth.** Work is delivered by pull request into `Rouxxel/MMSS`, base `main`.
2. **Sync before starting work.** Before creating a branch, bring the fork's `main` up to date with upstream:
   - `gh api -X POST repos/peresramirez/MMSS/merge-upstream -f branch=main`
   - then `git checkout main && git pull origin main`
3. **Never commit directly to `main`.** Create a topic branch from the updated `main` (for example `docs/<topic>`, `feat/<topic>`).
4. **Push the topic branch to the fork** (`origin`), then open a PR from `peresramirez:<branch>` to `Rouxxel:main`.
5. **After the upstream PR is merged,** sync the fork's `main` again (step 2) and delete the topic branch.
6. Do not open a PR against upstream without the user's confirmation of the title and scope.

## Opening the upstream PR

```bash
gh api repos/Rouxxel/MMSS/pulls \
  -f title="..." -f body="..." \
  -f head="peresramirez:<branch>" -f base="main"
```
