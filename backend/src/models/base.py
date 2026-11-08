"""
#############################################################################
### Contract base model
###
### @file base.py
### @author Sebastian Russo
### @date 2026
#############################################################################

Base class for every MMSS contract. Unknown fields are rejected (``extra="forbid"``)
and strings are trimmed. Top-level contracts carry ``schema_version``.
"""

#Native imports
from typing import Annotated, Literal

#Third-party imports
from pydantic import BaseModel, ConfigDict, Field

"""BASE-----------------------------------------------------------"""
SCHEMA_VERSION = "1.0"
SchemaVersion = Literal["1.0"]


class MmssModel(BaseModel):
    """Base for all inbound models, agent outputs, and API responses."""

    model_config = ConfigDict(extra="forbid", str_strip_whitespace=True)


"""SHARED CONSTRAINED TYPES-----------------------------------------------------------"""
Confidence = Annotated[float, Field(ge=0.0, le=1.0)]
Seconds = Annotated[float, Field(ge=0.0)]
ShortText = Annotated[str, Field(min_length=1, max_length=600)]
