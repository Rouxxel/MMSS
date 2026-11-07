---
inclusion: always
---

# MMSS coding standards

## Backend (Python 3.12, FastAPI)

### Template conventions to keep

- Every module starts with the template header block:

  ```python
  """
  #############################################################################
  ### <Short title>
  ###
  ### @file <file_name>.py
  ### @author <name>
  ### @date 2026
  #############################################################################

  <One paragraph describing the module.>
  """
  ```

- Import groups with the template comments: `#Native imports`, `#Third-party imports`, `#Other files imports`.
- Section separators: `"""SECTION-----------------------------------------------------------"""`.
- Use `log_handler` from `src.utils.custom_logger`. Never use `print`.
- Use `secure_file_io` for file reads and writes, with `set_allowed_root(DATA_DIR)`. Build paths from server-generated IDs only.

### Routers

- One router file per **resource** (for example `sessions_router.py`, `incidents_router.py`), not one per endpoint.
- Prefix, tag, routes, and rate limits come from `config_file.json` under `endpoints`. Do not hard-code them.
- Polling endpoints (`status`, `events`, `detections`, incident reads) allow 600 requests per minute. Upload allows 10 per minute.
- Routers stay thin. Business logic goes in `src/services/`.
- Errors are raised as `MmssError(type, status, detail)` and rendered as RFC 9457 `application/problem+json` by the global handler. Error `type` values are listed in `documentation/technical/API.md` section 3.

### Models and data

- Pydantic v2 models live in `src/models/`. Keep the template split (`*Base`, `*Create`, `*Update`, entity, `*Response`) where it fits.
- All inbound models and all agent outputs use `model_config = ConfigDict(extra="forbid")`.
- IDs are prefixed ULIDs from `src/utils/ids.py`.
- SQLAlchemy 2.x models in `src/resources/db/`. Every schema change has an Alembic migration.
- Pure logic modules (`zones/`, `events/`, `incidents/`, `investigation/`) do no I/O and never import `llm/`.

### Dependencies

- pip with `requirements.txt` (runtime) and `requirements-dev.txt` (pytest, hypothesis, pytest-cov, httpx, pylint).
- Pin exact versions (`package==x.y.z`). Install CPU-only PyTorch through `--extra-index-url`.

### Quality

- pylint with the repo's `backend/.pylintrc`.
- Type hints on every public function.
- Tests in `backend/tests/`, files named `test_*.py`. Use Hypothesis for invariants (`documentation/technical/DATA_CONTRACTS.md` section 4).
- Markers: `slow` (real model or real video), `llm` (real LLM). The default run excludes both.

## Frontend (Next.js, TypeScript)

- TypeScript `strict: true`. No `any` without a comment explaining why.
- API types come only from `npm run gen:api` (generated from `contracts/openapi.json`). Do not hand-write API types.
- Validate API responses with Zod at the boundary in `lib/api/`.
- Server state through TanStack Query. Polling uses `refetchInterval` and stops when a run is no longer active.
- Tailwind and shadcn/ui components. Dark theme. Status and priority always show a text label as well as color.
- No analytics, telemetry, or third-party scripts.
- Tests: Vitest and React Testing Library; fast-check for coordinate math; Playwright for the demo walkthrough.

## Definition of done (every task)

- Unit tests for new logic, and a property test where an invariant applies.
- Relevant scenario tests still pass.
- pylint and pytest pass (backend); ESLint, `tsc --noEmit`, and Vitest pass (frontend).
- If a contract changed: `schema_version` reviewed, `contracts/openapi.json` regenerated, `documentation/technical/DATA_CONTRACTS.md` updated.
- No prohibited capability or language introduced (see `ai-safety.md`).
- The matching task in `.kiro/specs/<side>/tasks.md` is checked off.

## Privacy and detection rules (code)

- Image-handling functions (frame store, evidence writer, crop writer, API image responses, vision client) take `RedactedFrame` only. Create it only with `Redactor.apply()`.
- Redaction is fail-closed: on any error drop the frame and count it. There is no setting that disables redaction. Tests use `FakeRedactor`.
- Never save faces or plates as detections, events, or crops. Only counts.
- Detections use `object_group` and `class_name` validated by the class registry. Weapon-like groups end in `_candidate`.
- Detector adapters implement the `Detector` protocol, report availability, and never raise on a missing weight file. They report `available = false`.
- Alert messages and incident titles come from fixed templates in pure modules. No model writes them.
- Priority comes from `priority_for(...)` (policy-v2). Never from model text.
- Camera URLs are encrypted at rest, masked in responses, and never logged.

## Checklists in plans

- The implementation plans are the single place for subtask checkboxes. Tick `[x]` in the same commit as the work.
- Spec `tasks.md` files hold phase-level checkboxes. Tick a phase there only when all its subtasks in the plan are ticked and its demo works.
- Use the subtask ID in the commit message (`B2.8: ...`, `F5.1: ...`).
