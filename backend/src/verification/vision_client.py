"""
#############################################################################
### Vision client
###
### @file vision_client.py
### @author Sebastian Russo
### @date 2026
#############################################################################

Sends up to three redacted crops of a candidate to an OpenAI-compatible multimodal endpoint
and returns a validated `VerificationAnswer`. The first thing `verify` does is check that
every crop is a `RedactedFrame` (INV-17). The base64 data URLs exist only inside this class:
they are never logged and never returned. `StubVisionClient` returns scripted answers for
tests, including bad ones. A token bucket limits calls per minute, and answers are cached per
candidate so the same object is not sent twice within a short time.
"""

#Native imports
import json
import time
from dataclasses import dataclass
from typing import Any, Callable, Optional, Protocol

from src.agents.narrative import load_prompt
from src.llm.client import LLMError
from src.redaction.types import RedactedFrame, require_redacted
from src.resources.storage.frame_store import data_url
from src.utils.custom_logger import log_handler
from src.verification.answer import VerificationAnswer

PROMPT_VERSION = "verify-v1"
MAX_CROPS = 3


@dataclass(frozen=True)
class CandidateInfo:
    """What the model is told about the candidate. Camera and class names go in a data block."""

    candidate_key: str
    object_group: str
    class_name: str
    phrase: str


class VisionClient(Protocol):
    """Asks a multimodal model about redacted crops of one candidate."""

    model: str

    def verify(self, crops: list[RedactedFrame], candidate: CandidateInfo, extra: Optional[dict] = None
               ) -> VerificationAnswer:
        """Return a validated answer or raise LLMError."""


class OpenAICompatibleVisionClient:
    """Chat completion with image content against any OpenAI-compatible endpoint."""

    def __init__(self, base_url: str, api_key: str, model: str, timeout_seconds: float = 30.0):
        from openai import OpenAI  # pylint: disable=import-outside-toplevel
        self.model = model
        self._client = OpenAI(base_url=base_url, api_key=api_key or "not-needed", timeout=timeout_seconds,
                              max_retries=0)

    def verify(self, crops: list[RedactedFrame], candidate: CandidateInfo, extra: Optional[dict] = None
               ) -> VerificationAnswer:
        redacted = [require_redacted(c) for c in crops][:MAX_CROPS]  #INV-17: only redacted pixels leave this process
        if not redacted:
            raise LLMError("no crops to verify")
        block = {"candidate": {"object_group": candidate.object_group, "class_name": candidate.class_name,
                               "phrase": candidate.phrase}, **(extra or {})}
        content: list[dict[str, Any]] = [{"type": "text", "text": json.dumps(block, ensure_ascii=False)}]
        content += [{"type": "image_url", "image_url": {"url": data_url(c)}} for c in redacted]
        started = time.perf_counter()
        try:
            reply = self._client.chat.completions.create(
                model=self.model, temperature=0, max_tokens=600,
                messages=[{"role": "system", "content": load_prompt(PROMPT_VERSION)},
                          {"role": "user", "content": content}],
                response_format={"type": "json_object"},
            )
            parsed = VerificationAnswer.model_validate_json(reply.choices[0].message.content or "")
        except LLMError:
            raise
        except Exception as exc:  # pylint: disable=broad-exception-caught
            raise LLMError(f"vision request failed: {type(exc).__name__}") from exc
        log_handler.info(f"Vision call ok model={self.model} crops={len(redacted)} "
                         f"latency_ms={int((time.perf_counter() - started) * 1000)}")
        return parsed


class StubVisionClient:
    """Scripted replies per call: a dict (valid answer), a string (raw JSON) or an Exception."""

    model = "stub-vision"

    def __init__(self, replies: list[Any]):
        self._replies = list(replies)
        self.calls: list[dict[str, Any]] = []

    def verify(self, crops: list[RedactedFrame], candidate: CandidateInfo, extra: Optional[dict] = None
               ) -> VerificationAnswer:
        redacted = [require_redacted(c) for c in crops]  #Same gate as the real client
        self.calls.append({"crops": len(redacted), "candidate": candidate, "extra": extra or {}})
        if not self._replies:
            raise LLMError("no scripted reply left")
        reply = self._replies.pop(0)
        if isinstance(reply, Exception):
            raise LLMError(str(reply)) from reply
        try:
            return (VerificationAnswer.model_validate_json(reply) if isinstance(reply, str)
                    else VerificationAnswer.model_validate(reply))
        except Exception as exc:  # pylint: disable=broad-exception-caught
            raise LLMError("reply did not match the answer schema") from exc


class RateLimiter:
    """Token bucket: at most ``per_minute`` calls per minute. The clock can be injected."""

    def __init__(self, per_minute: int, clock: Callable[[], float] = time.monotonic):
        self._capacity = max(1, per_minute)
        self._tokens = float(self._capacity)
        self._rate = self._capacity / 60.0
        self._clock = clock
        self._last = clock()

    def allow(self) -> bool:
        """Take one token if available."""
        now = self._clock()
        self._tokens = min(self._capacity, self._tokens + (now - self._last) * self._rate)
        self._last = now
        if self._tokens >= 1.0:
            self._tokens -= 1.0
            return True
        return False


class AnswerCache:
    """Remembers a stored answer per (run_id, candidate_key) for ``ttl_seconds``."""

    def __init__(self, ttl_seconds: float = 60.0, clock: Callable[[], float] = time.monotonic):
        self._ttl, self._clock = ttl_seconds, clock
        self._items: dict[tuple[str, str], tuple[float, Any]] = {}

    def get(self, run_id: str, key: str) -> Any:
        """The cached value, or None."""
        entry = self._items.get((run_id, key))
        if entry and self._clock() - entry[0] <= self._ttl:
            return entry[1]
        return None

    def put(self, run_id: str, key: str, value: Any) -> None:
        """Remember a value."""
        self._items[(run_id, key)] = (self._clock(), value)
