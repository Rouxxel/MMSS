"""
#############################################################################
### Grounding validator
###
### @file grounding.py
### @author Sebastian Russo
### @date 2026
#############################################################################

Checks model-written text against what the agent was allowed to cite. Returns violation
codes; an empty list means the text is accepted. Pure code: no I/O, no model calls.
Checks: event IDs, track numbers, clock times, durations in seconds, frame numbers,
prohibited terms (with common inflections), identity terms, and length.
"""

#Native imports
import re
from dataclasses import dataclass, field
from typing import Iterable

from src.llm.prohibited_terms import IDENTITY_TERMS, PROHIBITED_TERMS

MIN_LENGTH, MAX_LENGTH = 1, 600
SECONDS_TOLERANCE = 0.1

TRACK_RE = re.compile(r"(?:#|\btrack\s+#?)(\d+)", re.I)
CLOCK_RE = re.compile(r"(?<![\d.])\d{1,2}:\d{2}(?::\d{2})?(?:\.\d+)?(?![\d:])")
SECONDS_RE = re.compile(r"(?<![\d.:])(\d+(?:\.\d+)?)\s?(?:s|secs?|seconds)\b", re.I)
FRAME_RE = re.compile(r"\bframes?\s+#?(\d+)\b", re.I)
EVENT_ID_RE = re.compile(r"\bevt_[0-9A-Za-z]+\b")

#Inflections allowed after a prohibited stem (suspect -> suspects, loiter -> loitering, ...)
_SUFFIX = r"(?:s|es|ed|er|ers|ing|ion|ions|al|ly)?"


def _word_regex(terms: Iterable[str], suffix: str = _SUFFIX) -> re.Pattern:
    stems = sorted({t for t in terms}, key=len, reverse=True)
    return re.compile(r"\b(?:" + "|".join(re.escape(t) for t in stems) + r")" + suffix + r"\b", re.I)


PROHIBITED_RE = _word_regex(PROHIBITED_TERMS)
IDENTITY_RE = _word_regex(IDENTITY_TERMS, suffix="")


@dataclass(frozen=True)
class AllowedReferences:
    """What an agent may mention. Built by the context builder from the incident's own data."""

    event_ids: frozenset[str] = frozenset()
    track_ids: frozenset[int] = frozenset()
    display_times: frozenset[str] = frozenset()
    seconds_values: tuple[float, ...] = ()
    frame_numbers: frozenset[int] = frozenset()


@dataclass
class Violations:
    """Collected violation codes (each code once, in discovery order)."""

    codes: list[str] = field(default_factory=list)

    def add(self, code: str) -> None:
        """Record a code once."""
        if code not in self.codes:
            self.codes.append(code)


def find_prohibited(text: str) -> list[str]:
    """Prohibited words found in ``text`` (lowercased, unique)."""
    return sorted({m.group(0).lower() for m in PROHIBITED_RE.finditer(text)})


def validate_text(text: str, allowed: AllowedReferences) -> list[str]:
    """Violation codes for one text field."""
    found = Violations()
    if not MIN_LENGTH <= len(text.strip()) <= MAX_LENGTH:
        found.add("length")
    if PROHIBITED_RE.search(text):
        found.add("prohibited_term")
    if IDENTITY_RE.search(text):
        found.add("identity_term")
    for match in TRACK_RE.finditer(text):
        if int(match.group(1)) not in allowed.track_ids:
            found.add("unknown_track_id")
    for match in CLOCK_RE.finditer(text):
        if match.group(0) not in allowed.display_times:
            found.add("unknown_time")
    for match in SECONDS_RE.finditer(text):
        value = float(match.group(1))
        if not any(abs(value - known) <= SECONDS_TOLERANCE for known in allowed.seconds_values):
            found.add("unknown_time")
    for match in FRAME_RE.finditer(text):
        if int(match.group(1)) not in allowed.frame_numbers:
            found.add("unknown_frame")
    for match in EVENT_ID_RE.finditer(text):
        if match.group(0) not in allowed.event_ids:
            found.add("unknown_event_id")
    return found.codes


def validate_event_ids(event_ids: Iterable[str], allowed: AllowedReferences) -> list[str]:
    """``unknown_event_id`` when any cited event ID is not allowed."""
    return ["unknown_event_id"] if any(e not in allowed.event_ids for e in event_ids) else []


def validate_fields(texts: Iterable[str], event_ids: Iterable[str], allowed: AllowedReferences) -> list[str]:
    """All violation codes for a response: every text field and every cited event ID."""
    codes = Violations()
    for text in texts:
        for code in validate_text(text, allowed):
            codes.add(code)
    for code in validate_event_ids(event_ids, allowed):
        codes.add(code)
    return codes.codes
