"""
#############################################################################
### Phase 8 wording tests
###
### @file test_phase8_wording.py
### @author Sebastian Russo
### @date 2026
#############################################################################

Reading the demo report aloud found "1 uncertainties are listed below." The count in the summary
sentence must agree with its noun.
"""

#Third-party imports
import pytest

from src.agents import templates


@pytest.mark.parametrize("count,expected", [
    (0, "0 uncertainties are"), (1, "1 uncertainty is"), (2, "2 uncertainties are"), (11, "11 uncertainties are"),
])
def test_uncertainty_phrase_agrees_with_the_count(count, expected):
    assert templates.uncertainty_phrase(count) == expected


@pytest.mark.parametrize("template", [templates.SUMMARY, templates.SUMMARY_NO_PRIORITY, templates.SUMMARY_CANDIDATE])
def test_summary_templates_end_with_the_phrase(template):
    assert template.endswith("{uncertainty_phrase} listed below.")
    assert "uncertainty_count" not in template
