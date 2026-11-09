"""
#############################################################################
### Narrative generation with validation and fallback
###
### @file narrative.py
### @author Sebastian Russo
### @date 2026
#############################################################################

The one place where model text enters the system. Flow: if no client is configured, use the
template. Otherwise call the model, validate the reply (schema, grounding, prohibited and
identity terms, length), retry once with the violation codes, and fall back to the template
on a second failure, a timeout or a transport error. The model can only supply text; it
never sets priority, titles, timestamps, track IDs or evidence.
"""

#Native imports
import time
from typing import Any, Callable, Optional, TypeVar

#Third-party imports
from pydantic import BaseModel

from src.llm.client import LLMClient, LLMError
from src.llm.grounding import AllowedReferences, validate_fields
from src.models.common import Generation
from src.models.enums import GenerationMethod
from src.utils.custom_logger import log_handler

T = TypeVar("T", bound=BaseModel)

PROMPT_DIR = __file__.rsplit("narrative.py", 1)[0] + "prompts"


def load_prompt(name: str) -> str:
    """Read a versioned prompt file such as `behavior-v1.md`."""
    with open(f"{PROMPT_DIR}/{name}.md", encoding="utf-8") as handle:
        return handle.read()


def narrate(
    llm: Optional[LLMClient], *, prompt: str, payload: dict[str, Any], schema: type[T], allowed: AllowedReferences,
    texts_of: Callable[[T], list[str]], event_ids_of: Callable[[T], list[str]], template: Callable[[], T],
) -> tuple[T, Generation]:
    """Return a validated reply (or the template reply) and how it was produced."""
    if llm is None:
        return template(), Generation(method=GenerationMethod.TEMPLATE_FALLBACK, prompt_version=prompt,
                                      fallback_reason="llm_disabled")
    system = load_prompt(prompt)
    violations: list[str] = []
    started = time.perf_counter()
    for attempt in range(2):
        data = dict(payload)
        if violations:
            data["previous_violations"] = violations
        try:
            reply = llm.complete(system, data, schema)
        except LLMError as exc:
            log_handler.warning(f"LLM attempt failed prompt={prompt} attempt={attempt} error={type(exc).__name__}")
            violations = ["transport_or_schema"]
            continue
        violations = validate_fields(texts_of(reply), event_ids_of(reply), allowed)
        if not violations:
            return reply, Generation(
                method=GenerationMethod.LLM, model=getattr(llm, "model", None), prompt_version=prompt,
                latency_ms=int((time.perf_counter() - started) * 1000),
            )
        log_handler.warning(f"LLM reply rejected prompt={prompt} violations={','.join(violations)}")
    reason = f"grounding:{violations[0]}" if violations and violations[0] != "transport_or_schema" else "llm_error"
    return template(), Generation(method=GenerationMethod.TEMPLATE_FALLBACK, prompt_version=prompt,
                                  fallback_reason=reason)
