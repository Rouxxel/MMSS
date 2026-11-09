"""
#############################################################################
### LLM client
###
### @file client.py
### @author Sebastian Russo
### @date 2026
#############################################################################

`LLMClient` is the only interface agents know. `OpenAICompatibleClient` talks to any
OpenAI-compatible chat endpoint (structured output when the server supports it, JSON mode
otherwise) and validates the reply into the agent's response model. `StubClient` returns
scripted replies, including deliberately bad ones, so retry and fallback paths are testable.
The prompt payload is never logged at INFO and the API key is never logged.
"""

#Native imports
import json
import time
from typing import Any, Optional, Protocol, TypeVar

#Third-party imports
from pydantic import BaseModel, ValidationError

from src.utils.custom_logger import log_handler

T = TypeVar("T", bound=BaseModel)

DEFAULT_MAX_TOKENS = 600


class LLMError(Exception):
    """A transport, timeout or parsing failure. Callers treat it as a failed attempt."""


class LLMClient(Protocol):
    """Sends a system prompt and a JSON payload; returns a validated response model."""

    model: str

    def complete(self, system: str, payload: dict[str, Any], schema: type[T], *,
                 max_tokens: int = DEFAULT_MAX_TOKENS) -> T:
        """Return the reply parsed into ``schema`` or raise LLMError."""


class OpenAICompatibleClient:
    """Chat completions against any OpenAI-compatible endpoint."""

    def __init__(self, base_url: str, api_key: str, model: str, timeout_seconds: float = 20.0):
        from openai import OpenAI  # pylint: disable=import-outside-toplevel
        self.model = model
        self._client = OpenAI(base_url=base_url, api_key=api_key or "not-needed", timeout=timeout_seconds,
                              max_retries=0)  #Our own retry logic handles retries

    def complete(self, system: str, payload: dict[str, Any], schema: type[T], *,
                 max_tokens: int = DEFAULT_MAX_TOKENS) -> T:
        started = time.perf_counter()
        messages = [
            {"role": "system", "content": system},
            {"role": "user", "content": json.dumps(payload, ensure_ascii=False)},
        ]
        formats = [
            {"type": "json_schema", "json_schema": {"name": schema.__name__, "schema": schema.model_json_schema(),
                                                     "strict": True}},
            {"type": "json_object"},
        ]
        last_error: Optional[Exception] = None
        for response_format in formats:
            try:
                reply = self._client.chat.completions.create(
                    model=self.model, temperature=0, max_tokens=max_tokens, messages=messages,
                    response_format=response_format,
                )
                raw = reply.choices[0].message.content or ""
                parsed = schema.model_validate_json(raw)
                log_handler.info(f"LLM call ok model={self.model} latency_ms={int((time.perf_counter() - started) * 1000)}")
                return parsed
            except ValidationError as exc:
                raise LLMError("reply did not match the response schema") from exc
            except Exception as exc:  # pylint: disable=broad-exception-caught
                last_error = exc  #Maybe the server lacks json_schema support; try JSON mode next
        raise LLMError(f"request failed: {type(last_error).__name__}") from last_error


class StubClient:
    """Scripted replies per call. An entry is a dict (valid reply), a string (raw JSON) or an Exception."""

    model = "stub"

    def __init__(self, replies: list[Any]):
        self._replies = list(replies)
        self.calls: list[dict[str, Any]] = []

    def complete(self, system: str, payload: dict[str, Any], schema: type[T], *,
                 max_tokens: int = DEFAULT_MAX_TOKENS) -> T:
        self.calls.append({"system": system, "payload": payload, "schema": schema.__name__})
        if not self._replies:
            raise LLMError("no scripted reply left")
        reply = self._replies.pop(0)
        if isinstance(reply, Exception):
            raise LLMError(str(reply)) from reply
        try:
            return schema.model_validate_json(reply) if isinstance(reply, str) else schema.model_validate(reply)
        except ValidationError as exc:
            raise LLMError("reply did not match the response schema") from exc


def build_llm_client() -> Optional[LLMClient]:
    """The configured client, or None when the text LLM is disabled or not configured."""
    from src.core_specs.configuration.settings import get_settings  # pylint: disable=import-outside-toplevel
    settings = get_settings()
    if not settings.llm_enabled or not settings.llm_model:
        return None
    return OpenAICompatibleClient(settings.llm_base_url, settings.llm_api_key.get_secret_value(),
                                  settings.llm_model, settings.llm_timeout_seconds)
