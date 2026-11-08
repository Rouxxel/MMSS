"""
#############################################################################
### Verification contract
###
### @file verification.py
### @author Sebastian Russo
### @date 2026
#############################################################################

Result of the second check of a candidate: a second-opinion detector on a redacted
crop and, when enabled, a vision-language model. Descriptions describe the object,
never people. Stored crop paths are internal and not part of this contract.
"""

#Native imports
from typing import Optional

#Third-party imports
from pydantic import AwareDatetime, Field

#Other files imports
from src.models.base import MmssModel, SchemaVersion, ShortText
from src.models.common import FrameRef, Generation
from src.models.enums import InterpretationConfidence, VerificationMethod, VerificationVerdict
from src.models.id_types import IncidentId, VerificationId

"""VERIFICATION MODEL-----------------------------------------------------------"""
class Verification(MmssModel):
    schema_version: SchemaVersion = "1.0"
    verification_id: VerificationId
    incident_id: IncidentId
    method: VerificationMethod
    model: Optional[str] = None
    verdict: VerificationVerdict
    confidence: Optional[InterpretationConfidence] = None
    object_description: Optional[ShortText] = None
    visible_evidence: list[ShortText] = Field(default_factory=list, max_length=5)
    alternative_explanations: list[ShortText] = Field(default_factory=list, max_length=5)
    evidence_frames: list[FrameRef] = Field(default_factory=list)
    generation: Generation
    created_at: AwareDatetime
