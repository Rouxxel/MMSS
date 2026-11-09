"""
#############################################################################
### Review priority policy (policy-v2)
###
### @file policy.py
### @author Sebastian Russo
### @date 2026
#############################################################################

Pure function from structured rule data to a review priority and a policy ID.
Priority never comes from model text and never from evidence quality. The first
matching row of the table wins.
"""

#Native imports
from typing import Optional

HAZARD_HIGH_RISK_LABELS = frozenset({"radioactive", "biohazard", "explosive", "toxic"})


def priority_for(
    rule_id: str, *, measured: Optional[float] = None, threshold: Optional[float] = None,
    verdict: str = "unavailable", detector_confidence: float = 0.0, label_class: Optional[str] = None,
) -> tuple[str, str]:
    """Return ``(priority, policy_id)`` for a rule and its measured values."""
    if rule_id == "prolonged_presence":
        if measured is not None and threshold is not None and measured >= 2 * threshold:
            return "high", "P-1"
        return "medium", "P-2"
    if rule_id == "restricted_entry":
        return "low", "P-3"
    if rule_id == "weapon_candidate":
        if verdict == "confirmed" and detector_confidence >= 0.5:
            return "high", "P-4"
        return ("low", "P-6") if verdict == "not_confirmed" else ("medium", "P-5")
    if rule_id == "fire_or_smoke":
        return ("high", "P-7") if verdict == "confirmed" else ("medium", "P-8")
    if rule_id == "hazard_label":
        return ("medium", "P-9") if label_class in HAZARD_HIGH_RISK_LABELS else ("low", "P-10")
    return "low", "P-11"  #animal_presence and anything else
