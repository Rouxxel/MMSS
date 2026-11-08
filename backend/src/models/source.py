"""
#############################################################################
### Camera source contracts
###
### @file source.py
### @author Sebastian Russo
### @date 2026
#############################################################################

A live camera source the operator owns or is authorized to use. The create
request carries the stream URL once (as a secret). Responses carry a masked URL
only and never the credentials.
"""

#Native imports
from typing import Optional

#Third-party imports
from pydantic import AwareDatetime, Field, SecretStr, field_validator

#Other files imports
from src.models.base import MmssModel, SchemaVersion
from src.models.enums import SourceKind, SourceStatus
from src.models.id_types import SourceId

"""SOURCE MODELS-----------------------------------------------------------"""
class AuthorizationInput(MmssModel):
    confirmed: bool
    confirmed_by: str = Field(min_length=1, max_length=80)

    @field_validator("confirmed")
    @classmethod
    def _must_be_true(cls, value: bool) -> bool:
        if value is not True:
            raise ValueError("you must confirm that you own the camera or are authorized to use it")
        return value


class SourceAuthorization(MmssModel):
    confirmed: bool
    confirmed_by: str
    confirmed_at: AwareDatetime


class SourceCreate(MmssModel):
    name: str = Field(min_length=1, max_length=80)
    kind: SourceKind
    url: SecretStr = Field(min_length=8, max_length=2048)
    authorization: AuthorizationInput


class Source(MmssModel):
    schema_version: SchemaVersion = "1.0"
    source_id: SourceId
    name: str
    kind: SourceKind
    url_masked: str
    has_credentials: bool
    authorization: SourceAuthorization
    status: SourceStatus
    last_frame_age_seconds: Optional[float] = Field(default=None, ge=0)
    created_at: AwareDatetime


class SourceList(MmssModel):
    items: list[Source]


class SourceTestResponse(MmssModel):
    status: SourceStatus
    #Redacted preview frame (faces and plates blurred), JPEG encoded as base64
    preview_jpeg_base64: Optional[str] = None
