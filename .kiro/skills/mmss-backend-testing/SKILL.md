---
name: mmss-backend-testing
description: "How to write and run MMSS backend tests with pytest and Hypothesis. Use when adding unit, property, integration, or scenario tests, writing fixtures (temp data dir, test database, fixture MP4, TestClient), using FakeDetector, SyntheticVideoSource, PassthroughTracker, or StubClient, adding pytest markers, testing import boundaries, or checking determinism and the OpenAPI snapshot."
---

# Backend testing in MMSS

Strategy and the full test lists: `documentation/quality/TESTING_STRATEGY.md`. Invariants: `documentation/technical/DATA_CONTRACTS.md` section 4.

## Config

`backend/pytest.ini`:

```ini
[pytest]
testpaths = tests
addopts = --strict-markers -m "not slow and not llm"
markers =
    slow: uses the real detector model or a real video
    llm: calls a real LLM endpoint
```

- Default run (and the save hook) excludes `slow` and `llm`. A later `-m` on the command line replaces the default, so `pytest -m slow` runs only slow tests.
- Remove `test_*.py` and `*_test.py` from `backend/.gitignore` (B1) or none of this gets committed.
- Run from `backend/`: `python -m pytest -q`. Lint: `pylint src` with the repo `.pylintrc`.

## Layout

```text
tests/
  conftest.py            shared fixtures
  strategies.py          Hypothesis strategies for contracts and event scripts
  fixtures/              contract_examples.py, scripts/*.json, tiny_h264.mp4
  unit/ property/ integration/ scenarios/
```

## Fixtures

```python
@pytest.fixture
def data_dir(tmp_path, monkeypatch):
    monkeypatch.setenv("DATA_DIR", str(tmp_path))
    secure_file_io.set_allowed_root(tmp_path)
    yield tmp_path
    secure_file_io.set_allowed_root(None)

@pytest.fixture
def client(db_session, data_dir):
    app.dependency_overrides[get_db] = lambda: db_session
    with TestClient(app) as c:
        yield c
    app.dependency_overrides.clear()
```

- Database: see `mmss-database-jobs` (separate `mmss_test` database, schema from Alembic, rollback or truncate per test).
- Rate limiter: disable it or give tests a high limit, except in the single test that checks 429.
- Never touch the real `DATA_DIR` or the dev database.

Fixture video, created at test time:

```python
@pytest.fixture
def tiny_mp4(tmp_path):
    path = tmp_path / "tiny.mp4"
    writer = cv2.VideoWriter(str(path), cv2.VideoWriter_fourcc(*"mp4v"), 10.0, (320, 180))
    for i in range(30):
        writer.write(np.full((180, 320, 3), i * 8 % 255, dtype=np.uint8))
    writer.release()
    return path
```

`mp4v` works with pip OpenCV builds that lack an H.264 encoder. It decodes fine for probe tests. Keep one small committed H.264 clip (synthetic, no people, a few hundred KB) for codec and streaming tests.

## Test doubles

| Double | Use |
| --- | --- |
| `FakeDetector` | scripted detections from `tests/fixtures/scripts/*.json` |
| `PassthroughTracker` | copies `track_id` from the script for exact scenario results |
| real `ByteTrack` on fake boxes | a few tests that exercise tracking |
| `SyntheticVideoSource` | frames with correct timestamps, no file |
| `StubClient` | scripted LLM responses including invalid ones |

A helper keeps scenario tests short:

```python
def run_scripted(db, script_name: str, **config) -> RunResult:
    """Run the full pipeline in-process (no worker) with FakeDetector and PassthroughTracker."""
```

It returns events, incidents, and findings for assertions. Scenario tests S-1 to S-8 use it with exact expected events.

## Property tests (Hypothesis)

```python
@settings(max_examples=200, deadline=None)
@given(obs=st.lists(st.booleans(), min_size=1, max_size=200), fps=st.integers(1, 10))
def test_zone_events_alternate(obs, fps):
    events = run_machine(obs, fps)
    kinds = [e.event_type for e in events if e.event_type in ("zone_entry", "zone_exit")]
    assert kinds == ["zone_entry", "zone_exit"] * (len(kinds) // 2)
```

- Properties P-1 to P-14 are listed in TESTING_STRATEGY section 4. Put the invariant ID in the test name or docstring.
- Build generators for domain shapes (stays, gaps, thresholds) in `tests/strategies.py`.
- Use `deadline=None` for anything that touches I/O. Do not suppress health checks without a comment.
- Hypothesis stores failing examples in `.hypothesis/`. It is already in `.gitignore`. Copy a failing case into a regular example test with `@example(...)`.

## Import boundaries

```python
def imports_of(path: Path) -> set[str]:
    tree = ast.parse(path.read_text(encoding="utf-8"))
    names: set[str] = set()
    for node in ast.walk(tree):
        if isinstance(node, ast.Import):
            names.update(a.name for a in node.names)
        elif isinstance(node, ast.ImportFrom):
            names.add(node.module or "")
    return names

@pytest.mark.parametrize("pkg", ["events", "zones", "incidents", "investigation"])
def test_pure_packages_have_no_llm_or_io_imports(pkg):
    banned = ("src.llm", "openai", "sqlalchemy", "cv2", "requests")
    for f in Path(f"src/{pkg}").rglob("*.py"):
        assert not any(m.startswith(banned) for m in imports_of(f)), f
```

## Other checks to keep green

- OpenAPI snapshot: committed `contracts/openapi.json` equals `app.openapi()`.
- Determinism (INV-11): run the same script twice and compare events, incidents, and priorities after dropping IDs and wall-clock fields.
- Contexts: no bytes or file paths (PROH-8).
- Prohibited terms: no template, prompt, or fixed string contains one (except documented negations).
- Migrations: upgrade to head and downgrade to base on an empty database.
- Real-video scenarios carry `@pytest.mark.slow`; timestamps within plus or minus 1.0 s, incident counts and priorities exact.

## Network and secrets

- Non-`llm` tests must not reach the network. Inject `StubClient`. As a guard, monkeypatch `socket.socket.connect` to fail in a session fixture, except for the database host.
- `llm` tests read `LLM_API_KEY` from the environment and skip when it is missing.

## Pitfalls

- A test that passes only because the rate limiter blocked the request.
- Sharing one session between the API and worker code paths in a test that checks locking.
- Asserting exact float timestamps. Round or use `pytest.approx`.
- Letting a slow test creep into the default run and make the save hook annoying. Keep the default run under about 30 seconds.

## v0.2 additions

### New doubles

| Double | Use |
| --- | --- |
| `FakeRedactor` | Scripted face and plate boxes per frame; applies the real pixelation; can be scripted to raise |
| Multi-group `FakeDetector` | Script entries with `object_group`, `class_name`, `confidence`, box |
| `FakeLiveSource` | Scripted frames, gaps, disconnects, under a fake clock |
| `StubVisionClient` | Scripted verdicts, invalid JSON, prohibited terms, timeouts |
| Local webhook receiver | Records requests (a tiny HTTP server fixture) |

### Tests to add

- Redaction: pixel checks, hold frames, plate fallback, fail-closed, constructor scan (`RedactedFrame(` only inside `src/redaction/`), leak check on files and API responses.
- Type enforcement: frame store, evidence writer, vision client reject raw arrays.
- Detector bank: availability, schedules, NMS merge, registry validation.
- Confirmation and association properties P-16 and P-17. Policy totality P-18. Live backlog P-19. Alert templates P-20.
- Scenarios S-11 to S-23.
- Sources: no authorization gives 422, no credentials in responses, stored value is encrypted.
- Auth: 401 without cookie when the token is set, login rate limit, `live-disabled` without token and key.
- Retention: only old live data is deleted.
- Import boundaries now include `perception/` and alert templates (no `openai`, `httpx`, `requests`, `cv2`, `sqlalchemy`).

### Fixtures for faces

Do not commit images of real people. Use scripted boxes with `FakeRedactor` for unit tests. For the real-model recall test (`slow`), download a small licensed or consented image set at test time into a temp folder and skip when it is absent.

### Time

Use a fake clock for live tests and the retention sweep. Never `sleep` for seconds in the default run.
