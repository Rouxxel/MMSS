"""
#############################################################################
### Phase 9 comparison logic tests
###
### @file test_phase9_compare_logic.py
### @author Sebastian Russo
### @date 2026
#############################################################################

The pure comparison functions: configuration differences, incident matching (greedy by overlap,
deterministic), and properties that must hold for any input: comparing a list with itself matches
everything, and swapping the two sides swaps only_in_base with only_in_other.
"""

#Third-party imports
from hypothesis import given, settings, strategies as st

from src.investigation.compare import IncidentKey, IncidentRow, config_differences, match_incidents

KEY = IncidentKey("prolonged_presence", "Left bay", "person", "person")
OTHER_KEY = IncidentKey("restricted_entry", "Right bay", "person", "person")


def config(**changes) -> dict:
    base = {"sampling_fps": 5.0, "confidence_threshold": 0.4, "thresholds": {}, "tracker": "bytetrack",
            "pipeline_version": "0.2.0", "llm_enabled": False, "detector_bank": [{"name": "general", "model": "rfdetr-nano"}],
            "alerts": {"min_priority": "medium", "webhook_enabled": False},
            "zones": [{"name": "Left bay", "polygon": [[0, 0], [1, 0], [1, 1]],
                       "rules": {"alert_on_entry": False, "dwell_threshold_seconds": 3.0, "groups": ["person"]}}]}
    base.update(changes)
    return base


def row(incident_id: str, start: float, end: float, priority: str = "high", key: IncidentKey = KEY) -> IncidentRow:
    return IncidentRow(incident_id, key, start, end, priority)


def test_equal_configurations_have_no_differences():
    assert config_differences(config(), config()) == []


def test_differences_are_listed_with_readable_values():
    other = config(sampling_fps=3.0, llm_enabled=True, thresholds={"firearm_candidate": 0.7},
                   zones=[{"name": "Left bay", "polygon": [[0, 0], [1, 0], [1, 1]],
                           "rules": {"alert_on_entry": True, "dwell_threshold_seconds": None, "groups": ["person"]}},
                          {"name": "Dock", "polygon": [[0, 0]], "rules": {}}])
    got = {field: (a, b) for field, a, b in config_differences(config(), other)}
    assert got["sampling_fps"] == ("5.0", "3.0") and got["llm_enabled"] == ("off", "on")
    assert got["thresholds"] == ("none", "firearm_candidate=0.7")
    assert got["zone 'Left bay': dwell_threshold_seconds"] == ("3.0", "off")
    assert got["zone 'Left bay': alert_on_entry"] == ("off", "on")
    assert got["zone 'Dock'"] == ("absent", "present")


def test_incidents_match_by_key_and_overlap_not_by_track():
    pairs = match_incidents([row("a", 10, 20)], [row("b", 12, 25)])
    assert [(p.outcome, p.base.incident_id, p.other.incident_id) for p in pairs] == [("same", "a", "b")]
    changed = match_incidents([row("a", 10, 20, "high")], [row("b", 12, 25, "medium")])
    assert changed[0].outcome == "priority_changed"


def test_different_zone_or_rule_or_time_does_not_match():
    pairs = match_incidents([row("a", 10, 20)], [row("b", 30, 40), row("c", 10, 20, key=OTHER_KEY)])
    assert sorted(p.outcome for p in pairs) == ["only_in_base", "only_in_other", "only_in_other"]


def test_greedy_matching_prefers_the_largest_overlap():
    pairs = match_incidents([row("a", 0, 10)], [row("far", 9, 30), row("near", 1, 9)])
    matched = [p for p in pairs if p.outcome == "same"]
    assert len(matched) == 1 and matched[0].other.incident_id == "near"
    assert [p.other.incident_id for p in pairs if p.outcome == "only_in_other"] == ["far"]


intervals = st.lists(st.tuples(st.integers(0, 200), st.integers(0, 40), st.sampled_from(["low", "medium", "high"]),
                               st.sampled_from([KEY, OTHER_KEY])), max_size=12)


def rows_from(data, prefix):
    return [row(f"{prefix}{i}", float(s), float(s + d), p, k) for i, (s, d, p, k) in enumerate(data)]


@settings(max_examples=150, deadline=None)
@given(data=intervals)
def test_comparing_a_list_with_itself_matches_every_incident(data):
    rows = rows_from(data, "x")
    pairs = match_incidents(rows, rows)
    assert all(p.outcome == "same" for p in pairs) and len(pairs) == len(rows)


@settings(max_examples=150, deadline=None)
@given(left=intervals, right=intervals)
def test_swapping_the_sides_swaps_the_outcomes(left, right):
    a, b = rows_from(left, "a"), rows_from(right, "b")
    forward, backward = match_incidents(a, b), match_incidents(b, a)
    swap = {"same": "same", "priority_changed": "priority_changed", "only_in_base": "only_in_other",
            "only_in_other": "only_in_base"}
    count = lambda pairs: sorted(p.outcome for p in pairs)  # noqa: E731
    assert count(forward) == sorted(swap[o] for o in count(backward))
    assert sum(p.base is not None for p in forward) == len(a) and sum(p.other is not None for p in forward) == len(b)
