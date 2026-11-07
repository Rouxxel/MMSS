---
name: mmss-database-jobs
description: "How to work with PostgreSQL, SQLAlchemy 2.x, Alembic, and the Postgres job queue in MMSS. Use when adding a table or migration, writing queries, claiming or cancelling jobs, writing the worker loop, heartbeats and stale-job sweeps, cascade deletes, the incident dedup constraint, cursor pagination, or the test database."
---

# Database and jobs in MMSS

Tables and relations: `documentation/technical/ARCHITECTURE.md` sections 8 and 9. Entity fields: `documentation/technical/DATA_CONTRACTS.md`.

## Setup

- Driver URL: `postgresql+psycopg://user:pass@db:5432/mmss` (psycopg 3).
- SQLAlchemy 2.x style only: `DeclarativeBase`, `Mapped`, `mapped_column`, `select()`. No legacy `Query`.
- Models live in `src/resources/db/models/`. One `Base` with a naming convention so Alembic can alter constraints later:

```python
from sqlalchemy import MetaData
from sqlalchemy.orm import DeclarativeBase

NAMING = {
    "ix": "ix_%(column_0_label)s",
    "uq": "uq_%(table_name)s_%(column_0_name)s",
    "ck": "ck_%(table_name)s_%(constraint_name)s",
    "fk": "fk_%(table_name)s_%(column_0_name)s_%(referred_table_name)s",
    "pk": "pk_%(table_name)s",
}

class Base(DeclarativeBase):
    metadata = MetaData(naming_convention=NAMING)
```

## Model conventions

- Primary keys are the prefixed ULID strings from `src/utils/ids.py`.
- Every child table has a foreign key with `ondelete="CASCADE"` and the relationship uses `passive_deletes=True`. Deleting a session must remove everything below it in the database.
- Timestamps: `DateTime(timezone=True)` with `server_default=func.now()`.
- Flexible blobs (`config` snapshot, event `attributes`, agent `output`) use `JSONB`. Validate them with Pydantic on the way in and out; the database does not enforce their shape.
- Incident dedup is a database constraint, not just code:

```python
class Incident(Base):
    __tablename__ = "incidents"
    __table_args__ = (
        UniqueConstraint("run_id", "rule_id", "zone_id", "track_id", "entry_event_id",
                         name="uq_incidents_dedup"),
    )
```

When it fires, catch `IntegrityError`, roll back, and load the existing row. Do not retry blindly.

## Sessions

- API: one session per request through `Depends(get_db)` that yields and closes.
- Worker: `with SessionLocal() as s:` per unit of work. Commit at step boundaries.
- Never share a session across threads. The heartbeat thread opens its own.

## Migrations

- Every schema change gets an Alembic migration in the same commit as the model change.
- Workflow: edit the model, run `alembic revision --autogenerate -m "short message"`, then read and fix the file. Autogenerate misses constraint renames, server defaults, and enum changes.
- The `api` container runs `alembic upgrade head` before starting Uvicorn. The `worker` must not migrate. Make `worker` depend on `api` being healthy in Compose.
- Never edit a migration after it is pushed. Add a new one.
- Test migrations: one test creates an empty database, runs `upgrade head`, then `downgrade base`.

## Job queue

Table `jobs`: `id`, `type`, `status`, `run_id`, `incident_id`, `attempts`, `cancel_requested`, `locked_at`, `heartbeat_at`, `error`, `created_at`.

Claim one job safely, even with more than one worker:

```python
def claim(session: Session, job_type: str) -> Job | None:
    stmt = (
        select(Job)
        .where(Job.status == "queued", Job.type == job_type)
        .order_by(Job.created_at)
        .limit(1)
        .with_for_update(skip_locked=True)
    )
    job = session.execute(stmt).scalars().first()
    if job is None:
        return None
    job.status = "running"
    job.locked_at = job.heartbeat_at = datetime.now(UTC)
    job.attempts += 1
    session.commit()          # releases the row lock; status is now "running"
    return job
```

Worker loop shape:

1. Poll every 1 s when idle (sleep, not busy wait).
2. Claim, then run the job in a `try`/`except`/`finally`.
3. Always end the job: `succeeded`, `failed` (with `error`), or `cancelled`.
4. A heartbeat thread updates `heartbeat_at` every 5 s while the job runs. Agent steps with slow LLM calls need it too.
5. Catch `KeyboardInterrupt` and `SIGTERM`, mark the current job failed with "worker stopped", then exit.

Sweep stale jobs on start and every 30 s:

```python
cutoff = datetime.now(UTC) - timedelta(seconds=60)
stale = session.execute(select(Job).where(Job.status == "running", Job.heartbeat_at < cutoff)).scalars().all()
for job in stale:
    job.status, job.error = "failed", "worker heartbeat lost"
    # run -> failed ; incident -> analysis_incomplete (with error). Never retry analyze_run.
session.commit()
```

Cancellation: the API sets `cancel_requested = true`. The pipeline reads it once per sampled frame (a primary-key lookup is cheap). On cancel: stop, close open incidents with `video_end` semantics, enqueue their investigations, mark the run `cancelled`.

## Writing detections and events

- Insert per sampled frame in one batch: `session.execute(insert(Detection), rows)` with a list of dicts. Do not add rows one by one through the ORM unit of work.
- Update run progress every 10 sampled frames, not every frame.
- Commit after each frame batch so the UI sees progress and a crash keeps partial data.

## Pagination

ULIDs sort by creation time, so use keyset pagination on `id`. The cursor is the last `id`, base64-encoded to stay opaque. Query `WHERE id < :cursor ORDER BY id DESC LIMIT :limit + 1`; if you get `limit + 1` rows, return `limit` and set `next_cursor`. Incident Center ordering is by status, priority, then `created_at`, so its cursor needs all three sort values.

## Test database

- A separate database `mmss_test` on the Compose `db` (or testcontainers).
- Session-scoped fixture creates the schema through Alembic `upgrade head`.
- Function-scoped fixture wraps each test in a transaction and rolls back, or truncates tables with `RESTART IDENTITY CASCADE`. Pick one and keep it.
- Tests that exercise `SKIP LOCKED` need two sessions; do not use the rollback fixture for those.

## Pitfalls

- Forgetting `passive_deletes=True` makes SQLAlchemy load children before delete.
- Autogenerate does not detect changes to `JSONB` contents or CHECK constraints reliably.
- A long transaction in the pipeline holds locks. Commit per frame batch.
- `datetime.utcnow()` is naive and deprecated. Use `datetime.now(UTC)`.

## v0.2 additions

- **New tables:** `sources`, `verifications`, `alerts` (all cascade from their parents; `sources` is not a child of a session, and a session references a source with `ON DELETE SET NULL`). Encrypted URL column is `Text`.
- **New job types:** `live_run` and `verify_incident`. Add them to the claim queries. `live_run` jobs have no natural end: heartbeats keep them alive, `cancel_requested` stops them, and the stale sweep marks a dead one `failed` and the source `offline`.
- **Incident dedup key** is now `(run_id, rule_id, subject_key, start_event_id)`. `subject_key` is a string column (zone ID, or `group:track_id`, or a static key).
- **Alerts:** one row per incident (`UNIQUE(incident_id)`). Update in place on verification. Store `channels` as JSONB.
- **Verification:** keep the crop file references in an internal column that the API never returns.
- **Retention sweep:** delete finished live runs older than `RETENTION_DAYS` (rows cascade) and their directories. Run daily in the worker with its own session. Test it with a fake clock.
- **Redaction stats** are counters on `analysis_runs` (integers). Do not add columns for coordinates.
- **Live runs** write detections and events in batches like file runs. Commit at least once per second so the UI sees progress.
