"""
#############################################################################
### Shared contract pieces
###
### @file common.py
### @author Sebastian Russo
### @date 2026
#############################################################################

Small models used by several contracts: bounding boxes, frame references, video
size, generation info, and the problem details shape documented in OpenAPI.
"""

#Native imports
from typing import Any, Optional

#Third-party imports
from pydantic import Field, model_validator

#Other files imports
from src.models.base import MmssModel
from src.models.enums import GenerationMethod
from src.models.id_types import RunId

"""COMMON MODELS-----------------------------------------------------------"""
class BoundingBox(MmssModel):
    """Box in source video pixels. ``x1 < x2`` and ``y1 < y2``."""

    x1: float = Field(ge=0)
    y1: float = Field(ge=0)
    x2: float = Field(ge=0)
    y2: float = Field(ge=0)

    @model_validator(mode="after")
    def _ordered(self) -> "BoundingBox":
        if not (self.x1 < self.x2 and self.y1 < self.y2):
            raise ValueError("bounding box must satisfy x1 < x2 and y1 < y2")
        return self


class FrameRef(MmssModel):
    """A sampled frame of a run. Frames have no separate ID."""

    run_id: RunId
    frame_number: int = Field(ge=0)


class VideoSize(MmssModel):
    width: int = Field(gt=0)
    height: int = Field(gt=0)


class Generation(MmssModel):
    """How a piece of text or a verdict was produced."""

    method: GenerationMethod
    model: Optional[str] = None
    prompt_version: Optional[str] = None
    latency_ms: Optional[int] = Field(default=None, ge=0)
    fallback_reason: Optional[str] = None


class ProblemDetails(MmssModel):
    """RFC 9457 problem details, documented in OpenAPI for error responses."""

    type: str
    title: str
    status: int
    detail: str = ""
    instance: str = ""
    errors: list[dict[str, Any]] = Field(default_factory=list)


class Page(MmssModel):
    """Cursor for list responses."""

    next_cursor: Optional[str] = None
