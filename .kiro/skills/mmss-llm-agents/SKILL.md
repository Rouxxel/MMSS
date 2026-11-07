---
name: mmss-llm-agents
description: "How to build the MMSS runtime agents, orchestrator, LLM client, grounding validator, prompts, and template fallbacks. Use when writing or changing anything in backend/src/agents, orchestration, llm, or investigation, when adding a prompt, when an LLM response fails validation, or when reviewing that the LLM can never set priority, timestamps, track IDs, or evidence."
---

# Runtime agents and LLM layer

Spec: the repo root `AGENTS.md`. Safety: `.kiro/steering/ai-safety.md`. Think of every agent as two layers:

1. A deterministic core that always runs and produces the facts, the priority, the timeline, and the template text.
2. An optional LLM layer that only rewrites narrative text, and is checked before it is accepted.

## Agent shape

```python
class Agent(Protocol):
    name: AgentName
    version: str
    def run(self, context: AgentContext, llm: LLMClient | None) -> AgentFinding: ...
```

- `run` is pure: context in, finding out. It never queries the database or reads files.
- `run` should not raise. The orchestrator also wraps each call and turns an exception into a finding with `status = failed`.
- Contexts are Pydantic models built by the orchestrator (one builder per agent). They hold structured data only.

## Context rules (PROH-8)

- No images, bytes, base64, or file paths. A unit test walks every context recursively and fails on `bytes`, and on strings that look like paths (`^[A-Za-z]:\\`, a leading `/`, or a trailing `.jpg`, `.png`, `.mp4`).
- Pre-format times. Agents receive `display_time` strings (`mm:ss.s`) and repeat them. They never compute or format times.
- Every context carries `allowed_references`:

```python
@dataclass(frozen=True)
class AllowedReferences:
    event_ids: frozenset[str]
    track_ids: frozenset[int]
    display_times: frozenset[str]
    seconds_values: tuple[float, ...]       # thresholds, measured, dwell, excess
    frame_numbers: frozenset[int]
```

- User-entered strings (session name, location, zone name) go into the JSON payload as data. Strip control characters, collapse newlines, and cap length at 120. They never appear in the system prompt.

## LLMClient

```python
class LLMClient(Protocol):
    def complete(self, system: str, payload: dict, schema: type[BaseModel], *, max_tokens: int = 600) -> BaseModel: ...
```

Implementations: `OpenAICompatibleClient` and `StubClient`. Agents only know the protocol.

`OpenAICompatibleClient` with the `openai` SDK:

```python
client = OpenAI(base_url=settings.llm_base_url, api_key=settings.llm_api_key,
                timeout=settings.llm_timeout_seconds, max_retries=0)
resp = client.chat.completions.create(
    model=settings.llm_model, temperature=0, max_tokens=max_tokens,
    messages=[{"role": "system", "content": system},
              {"role": "user", "content": json.dumps(payload, ensure_ascii=False)}],
    response_format={"type": "json_object"},      # or json_schema when the server supports it
)
raw = resp.choices[0].message.content
parsed = schema.model_validate_json(raw)          # extra="forbid"; raises on any mismatch
```

- Our own retry logic handles retries, so set SDK `max_retries=0`.
- Try structured output (`json_schema`) first if the provider supports it, then fall back to `json_object` with the schema described in the prompt. Whatever the server does, `model_validate_json` is the real gate.
- Provider differences to check in the B14 spike: some newer models want `max_completion_tokens` instead of `max_tokens`, and some reasoning models reject `temperature`. Put these behind settings, do not scatter conditionals.
- Never log the prompt payload at INFO or the API key at any level. Log model, latency, and result code.
- Timeout and any transport error raise `LLMError`. Callers treat it as a failed attempt.

`StubClient` returns scripted responses keyed by agent name and attempt number, including bad ones (invalid JSON, ungrounded IDs, prohibited terms, timeouts). It makes fallback tests deterministic.

## Grounding validator (`src/llm/grounding.py`)

Returns a list of violation codes. Empty means accept.

| Code | Check |
| --- | --- |
| `schema` | JSON parses into the response model with `extra="forbid"` |
| `unknown_event_id` | every cited event ID is in `allowed.event_ids` |
| `unknown_track_id` | every `#N` or `track N` is in `allowed.track_ids` |
| `unknown_time` | every clock token (`mm:ss`, `mm:ss.s`, `h:mm:ss`) is in `allowed.display_times`; every `N s` or `N seconds` matches a value in `seconds_values` within 0.1 |
| `unknown_frame` | every cited frame number is in `allowed.frame_numbers` |
| `prohibited_term` | no term from `prohibited_terms.py` (case-insensitive, word boundaries, inflections) |
| `identity_term` | no names, faces, gender, age, ethnicity, or clothing-based identification words |
| `length` | each text field has 1 to 600 characters |

Starter patterns (tune with tests):

```python
TRACK_RE = re.compile(r"(?:#|\btrack\s+#?)(\d+)", re.I)
CLOCK_RE = re.compile(r"\b\d{1,2}:\d{2}(?::\d{2})?(?:\.\d+)?\b")
SECONDS_RE = re.compile(r"\b(\d+(?:\.\d+)?)\s?(?:s|secs?|seconds)\b", re.I)
```

`prohibited_terms.py` holds the list from `ai-safety.md` once. Build the regex from it with `\b` anchors and allow common suffixes (`s`, `ed`, `ing`, `ion`, `al`). The same module is imported by the tests and by the frontend copy check, so keep it free of imports.

Fixed system text (limitations, priority disclaimer, authorization statement) is not validated. It is a constant. Only LLM output goes through the validator.

## Failure handling

1. Call, then validate. On violations, retry once with the violation codes appended to the user message as data.
2. On a second failure, a timeout, or `LLMError`: use the template text.
3. Record `generation.method = "template_fallback"` and `generation.fallback_reason` such as `grounding:unknown_track_id` or `timeout`.
4. The finding status stays `completed` because the deterministic core succeeded.
5. With `LLM_ENABLED=false`, skip the LLM entirely and use templates with `generation.method = "deterministic"` for facts and `"template_fallback"` only when an attempted LLM call failed. Decide this labeling once and test it, because the UI maps these values to provenance labels.

## Templates

- Plain `str.format` strings in `src/agents/templates.py` with named fields that are all pre-formatted values.
- Snapshot-test every template with a handcrafted context.
- Timeline descriptions and incident titles are fixed templates, never LLM text.

## Prompts

- Files in `src/agents/prompts/`, named `<agent>-v<N>.md` (for example `behavior-v1.md`).
- Contents: role, neutral-language rules, the prohibited term list, "cite only items in allowed_references", required JSON shape.
- Record `prompt_version` in `generation`. Change the version when you change the file.
- Test that no prompt file contains a user-entered placeholder.

## What the LLM must never control

| Item | Source |
| --- | --- |
| Review priority and policy ID | `priority_for(...)` in code |
| Rule results, thresholds, measured values | incident rules |
| Timeline entries and descriptions | fixed templates over events |
| Evidence frame selection | deterministic selector |
| Incident title | fixed template |
| Uncertainty list | union of agent uncertainties plus the fixed authorization statement |

Add a test where the stub LLM returns `"high"` in its text for a `medium` incident and assert the stored priority is still `medium`.

## Orchestrator

- Deterministic Python in `src/orchestration/`. One `investigate_incident(incident_id)` function.
- Order: Vision, Behavior, Risk, Investigator. One database transaction per step so partial progress survives a crash.
- Step failure rules: see `AGENTS.md` section 5.2. Vision failure means Behavior, Risk, Investigator still run and the incident ends `analysis_incomplete`. Risk failure means priority stays null and the report says "priority unavailable".
- Skip the job if findings already exist for this incident and agent version.
- On success set `awaiting_human_review`. Nothing sets `acknowledged` or `dismissed` except a human review.

## Manual evaluation

Before the demo, run 10 incidents with the real model (`llm` marker). Check tone, grounding, and prohibited terms by eye. Keep results in the PR description or chat, not in the repo.

## Pitfalls

- Accepting LLM output because it "looks fine". Always validate.
- Letting a template contain a prohibited word. Run the prohibited-term check over all templates in a test.
- Putting the zone name into the system prompt.
- Using the LLM for the incident title or the timeline.
