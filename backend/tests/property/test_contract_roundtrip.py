"""
#############################################################################
### Contract round-trip tests
###
### @file test_contract_roundtrip.py
### @author Sebastian Russo
### @date 2026
#############################################################################

Every contract example survives dump/validate unchanged and rejects extra fields.
"""

#Third-party imports
import pytest
from pydantic import ValidationError

#Other files imports
from tests.fixtures.contract_examples import EXAMPLES


@pytest.mark.parametrize("name", sorted(EXAMPLES))
def test_round_trip(name):
    original = EXAMPLES[name]
    again = type(original).model_validate_json(original.model_dump_json())
    assert again == original


@pytest.mark.parametrize("name", sorted(EXAMPLES))
def test_extra_fields_forbidden(name):
    original = EXAMPLES[name]
    data = original.model_dump(mode="json")
    data["unexpected_field"] = 1
    with pytest.raises(ValidationError):
        type(original).model_validate(data)
