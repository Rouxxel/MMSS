"""
#############################################################################
### Verification answer
###
### @file answer.py
### @author Sebastian Russo
### @date 2026
#############################################################################

The structured reply of a vision-language model about one candidate object, and its validator.
The text must describe the object only: it is rejected when it contains a prohibited term, an
identity term (age, gender, clothing used to identify, faces), a time, a track number or a
frame number, or when it is empty or too long.
"""

#Native imports
from typing import Literal

#Third-party imports
from pydantic import BaseModel, ConfigDict, Field

from src.llm.grounding import AllowedReferences, validate_text

NO_REFERENCES = AllowedReferences()  #A description of an object has nothing to cite


class VerificationAnswer(BaseModel):
    """What the vision-language model must return."""

    model_config = ConfigDict(extra="forbid")
    verdict: Literal["confirmed", "not_confirmed", "inconclusive"]
    object_description: str = Field(min_length=1, max_length=600)
    confidence: Literal["low", "medium", "high"]
    visible_evidence: list[str] = Field(default_factory=list, max_length=5)
    alternative_explanations: list[str] = Field(default_factory=list, max_length=5)


def validate_answer(answer: VerificationAnswer) -> list[str]:
    """Violation codes for every text field (empty list means accepted)."""
    codes: list[str] = []
    texts = [answer.object_description, *answer.visible_evidence, *answer.alternative_explanations]
    for text in texts:
        for code in validate_text(text, NO_REFERENCES):
            if code not in codes:
                codes.append(code)
    return codes
