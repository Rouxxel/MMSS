---
name: mmss-pydantic-contracts
description: "How to define and change MMSS data contracts with Pydantic v2. Use when creating or editing anything in backend/src/models, adding an enum, an ID type, a request or response model, an agent output model, or when a change might break contracts/openapi.json or the frontend. Covers extra=forbid, prefixed ULIDs, validators, schema_version, round-trip tests, and the contract change protocol."
---

# Pydantic contracts in MMSS

Source of truth: the models in `backend/src/models/`. Described by `documentation/technical/DATA_CONTRACTS.md`. The frontend consumes `contracts/openapi.json`. Change protocol: `.kiro/steering/event-contracts.md`.

## Base model

```python
from pydantic import BaseModel, ConfigDict

class MmssModel(BaseModel):
    model_config = ConfigDict(extra="forbid", str_strip_whitespace=True)
```

- Inbound models and agent outputs inherit this. Unknown fields are rejected.
- Keep the template split where it fits: `*Base`, `*Create`, `*Update`, entity, `*Response`.
- Every top-level contract carries `schema_version: Literal["1.0"] = "1.0"`.

## Enums

Use `StrEnum` (Python 3.12). Values are lowercase `snake_case` and match DATA_CONTRACTS section 2 exactly.

```python
from enum import StrEnum

class EventType(StrEnum):
    TRACK_STARTED = "track_started"
    ZONE_ENTRY = "zone_entry"
    ZONE_DWELL_THRESHOLD_EXCEEDED = "zone_dwell_threshold_exceeded"
    ZONE_EXIT = "zone_exit"
    TRACK_ENDED = "track_ended"
```

The declaration order of `EventType` is the tie-break order for event sequencing. Do not reorder members. Put the ordering in one function (`EVENT_TYPE_ORDER`) with a test.

## Prefixed IDs

ULIDs use Crockford base32 (no `I`, `L`, `O`, `U`).

```python
from typing import Annotated
from pydantic import StringConstraints

def prefixed_id(prefix: str):
    return Annotated[str, StringConstraints(pattern=rf"^{prefix}_[0-9A-HJKMNP-TV-Z]{{26}}$")]

SessionId = prefixed_id("ses")
RunId = prefixed_id("run")
```

Generate IDs only in `src/utils/ids.py`. Never accept IDs from clients on create endpoints.

## Constraints from the contract

- Strings: use `Field(min_length=..., max_length=...)` with the limits in DATA_CONTRACTS (session name 1 to 120, camera ID `^[A-Za-z0-9_-]{1,40}$`, location up to 200, note up to 2000).
- Floats: `confidence` in `[0.0, 1.0]`, `dwell_threshold_seconds` null or `[1, 3600]`.
- Datetimes: `AwareDatetime`. Store and return UTC.
- Bounding box: `x1 < x2` and `y1 < y2` in a `model_validator(mode="after")`.
- Zone polygon: 3 to 32 points, each coordinate in `[0.0, 1.0]`. Pydantic checks shape and range. Shapely checks simplicity and area in `zones/geometry.py`. Do not import Shapely into models.
- Cross-field rules go in `model_validator(mode="after")`. Example: `dismiss_reason` is required for `dismiss` and must be null otherwise; `note` is required for `annotate`.

## Agent outputs

- Each agent output model uses `extra="forbid"` and returns text fields with `Field(min_length=1, max_length=600)`.
- Event ID lists are `list[EventId]`. The grounding validator checks membership in `allowed_references`; the model only checks shape.

## Changing a contract

1. Edit the model.
2. Run `python scripts/export_openapi.py` from `backend/` (the `contract-sync` hook does this on save).
3. Read the diff of `contracts/openapi.json`.
4. Classify the change:

| Change | Kind | Action |
| --- | --- | --- |
| New optional field with a default | Additive | Keep `1.x`. Commit model, `openapi.json`, and DATA_CONTRACTS together. |
| New endpoint | Additive | Same. |
| New enum value | Risky | Frontend `switch` statements may break. Tell the partner. |
| Removed or renamed field, changed type, new required field, removed enum value | Breaking | Needs `2.0` and a migration. Tell the partner before pushing. |

5. Commit the model change and `contracts/openapi.json` in the same commit.
6. After the M0 freeze (Nov 9), only additive changes unless both agree.

## Tests

- Round trip for every model (P-12), using Hypothesis `from_type` or explicit builders:

```python
@given(st.from_type(Session))
def test_session_round_trip(m):
    assert Session.model_validate_json(m.model_dump_json()) == m
```

If `from_type` cannot satisfy a constrained type, write a strategy next to the model in `tests/strategies.py`.

- Forbid test: each inbound model rejects an unknown field.
- Enum test: each enum equals the documented value list.
- Snapshot test: committed `contracts/openapi.json` equals `app.openapi()`.

## Pitfalls

- Pydantic v2 uses `model_dump`, `model_validate`, `model_validate_json`. Do not use v1 names.
- `from_attributes=True` is needed when building a response model from an ORM row. Keep it in a separate `*Response` config, not in the base.
- Do not put mutable defaults on fields. Use `Field(default_factory=list)`.
- Floats in JSON: round timestamps to 3 decimals where they are created, not in the model.

## v0.2 additions

- New enums: `ObjectGroup`, `SessionSourceType`, `RunMode`, `SourceKind`, `SourceStatus`, `VerificationMethod`, `VerificationVerdict`, `AlertLevel`, `AlertStatus`. New values in `EventType` (`candidate_detected`, `candidate_cleared`), `RuleId`, `AgentName` (`visual_verification`), `GenerationMethod` (`vlm`), `JobType` (`live_run`, `verify_incident`).
- **Class registry:** one dict `CLASS_REGISTRY: dict[ObjectGroup, frozenset[str]]`. A `model_validator` on `Detection` checks `class_name` is allowed for `object_group`. Faces and plates have no entry, so they cannot be constructed as detections.
- **Weapon-like groups** end in `_candidate`. Do not add a group named `weapon` or `gun`.
- **Source create model** carries the full `url` once (`SecretStr`), `authorization` (`confirmed` must be `True`, enforced by a validator). The response model has `url_masked` and no `url` field at all.
- **Verification** text fields: `Field(min_length=1, max_length=600)`. The model forbids extra fields.
- **Alert** `message` is plain `str` set by code. A test checks it equals the template output.
- New ID prefixes: `src`, `ver`, `alr`.
- These are additive until M0, so edit freely before the freeze; after it only add optional fields.
