"""
#############################################################################
### Alert templates
###
### @file templates.py
### @author Sebastian Russo
### @date 2026
#############################################################################

Pure module. An alert is a message to the operator, built from a fixed template. A model never
writes alert text. The label comes from the incident title (itself a fixed template), the
camera name is user-entered and sanitized, and the verdict is one of four fixed phrases.
"""

#Native imports
import re
from typing import Optional

URGENT = (
    "Review recommended (urgent): {label} at {camera}, {time}. "
    "Automated check: {verdict}. Human review required."
)
NOTICE = "Review recommended: {label} at {camera}, {time}. Automated check: {verdict}."
URGENT_NO_CHECK = "Review recommended (urgent): {label} at {camera}, {time}. Human review required."
NOTICE_NO_CHECK = "Review recommended: {label} at {camera}, {time}."

VERDICT_PHRASE = {
    "confirmed": "confirmed",
    "not_confirmed": "not confirmed",
    "inconclusive": "inconclusive",
    "unavailable": "unavailable",
}

_CONTROL = re.compile(r"[\x00-\x1f\x7f]+")
USER_TEXT_LIMIT = 80
LEVEL_FOR_PRIORITY = {"high": "urgent", "medium": "notice"}
PRIORITY_RANK = {"low": 0, "medium": 1, "high": 2}


def clean(text: str) -> str:
    """Strip control characters, collapse whitespace and cap the length of user-entered text."""
    return " ".join(_CONTROL.sub(" ", text).split())[:USER_TEXT_LIMIT]


def alert_label(title: str) -> str:
    """The incident title with a lowercase first letter: 'Possible bladed object' -> 'possible bladed object'."""
    return title[:1].lower() + title[1:]


def alert_level(priority: Optional[str], min_priority: str = "medium") -> Optional[str]:
    """'urgent' for high, 'notice' for medium, None when below the configured minimum or unknown."""
    if priority is None or PRIORITY_RANK.get(priority, 0) < PRIORITY_RANK.get(min_priority, 1):
        return None
    return LEVEL_FOR_PRIORITY.get(priority, "notice")


def render_alert(level: str, title: str, camera: str, display_time: str, verdict: Optional[str]) -> str:
    """Fixed alert text. ``verdict`` None means the incident kind has no automated check (zone rules)."""
    fields = dict(label=alert_label(clean(title)), camera=clean(camera), time=display_time)
    if verdict is None:
        return (URGENT_NO_CHECK if level == "urgent" else NOTICE_NO_CHECK).format(**fields)
    return (URGENT if level == "urgent" else NOTICE).format(verdict=VERDICT_PHRASE[verdict], **fields)
