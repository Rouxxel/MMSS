"""
#############################################################################
### Event engine and incident rule tests
###
### @file test_events_engine.py
### @author Sebastian Russo
### @date 2026
#############################################################################

Scripted scenarios (entry, dwell, exit, flicker, track loss, video end, exit-pending
dwell) and properties P-2 to P-7 over random observation scripts.
"""

#Native imports
from itertools import count
from typing import Optional

#Third-party imports
import pytest
from hypothesis import given, settings, strategies as st

#Other files imports
from src.events.engine import EngineConfig, EngineEvent, EventEngine, TrackObs, ZoneSpec
from src.incidents.policy import priority_for
from src.incidents.rules import ZoneIncidentRules
from src.models.enums import EventType
from src.zones.geometry import build_polygon

POLY = build_polygon([(0.2, 0.2), (0.8, 0.2), (0.8, 0.8), (0.2, 0.8)])
IN, OUT = (0.5, 0.5), (0.05, 0.05)
ZONE_ID = "zon_" + "0" * 26


def zone(threshold: Optional[float] = 30.0, alert_on_entry: bool = False) -> ZoneSpec:
    return ZoneSpec(ZONE_ID, "Restricted", POLY, frozenset({"person"}), threshold, alert_on_entry)


def deterministic_ids():
    counter = count(1)
    return lambda prefix: f"{prefix}_{next(counter):026d}"


def run(frames, zones=None, config=None):
    """frames: list of (timestamp, {track_id: True/False/None}). None = not observed."""
    zones = zones if zones is not None else [zone()]
    engine = EventEngine(zones, config or EngineConfig(), id_factory=deterministic_ids())
    rules = ZoneIncidentRules(zones)
    events: list[EngineEvent] = []
    changes = []
    last = 0.0

    def feed(released):
        events.extend(released)
        for event in released:
            changes.extend(rules.process(event))

    for number, (ts, tracks) in enumerate(frames):
        last = ts
        observed = [TrackObs(t, "person", "person", 0.9, IN if inside else OUT)
                    for t, inside in tracks.items() if inside is not None]
        feed(engine.process_frame(number, ts, observed))
    feed(engine.finish())
    return events, changes, last


def seconds(start: float, stop: float, fps: float = 1.0, inside: bool = True, track: int = 1):
    n = int(round((stop - start) * fps))
    return [(round(start + i / fps, 3), {track: inside}) for i in range(n + 1)]


def types(events):
    return [e.event_type.value for e in events]


def of(events, event_type):
    return [e for e in events if e.event_type == event_type]


"""SCENARIOS-----------------------------------------------------------"""
def test_s1_prolonged_presence_opens_one_incident():
    frames = seconds(0, 4, inside=False) + seconds(5, 45, inside=True)[:41] + seconds(46, 50, inside=False)
    events, changes, _ = run(frames)
    assert types(events) == ["track_started", "zone_entry", "zone_dwell_threshold_exceeded", "zone_exit", "track_ended"]
    entry, dwell, exit_ = (of(events, t)[0] for t in
                           (EventType.ZONE_ENTRY, EventType.ZONE_DWELL_THRESHOLD_EXCEEDED, EventType.ZONE_EXIT))
    assert entry.timestamp == 5.0                       #First inside frame, not the confirmation frame
    assert dwell.timestamp == 35.0 and dwell.attributes["dwell_seconds"] == 30.0
    assert exit_.timestamp == 46.0 and exit_.attributes["reason"] == "left_zone"
    assert [e.sequence for e in events] == [1, 2, 3, 4, 5]
    assert [c.kind for c in changes] == ["opened", "closed"]
    draft = changes[-1].draft
    assert draft.primary_rule == "prolonged_presence" and draft.status == "pending_analysis"
    assert draft.review_priority == "medium" and draft.policy_id == "P-2"
    assert draft.end_seconds == 46.0 and draft.start_seconds == 5.0
    assert draft.title == "Prolonged presence in configured zone: Restricted"


def test_priority_boundary_is_high_at_twice_threshold():
    frames = seconds(0, 80, inside=True) + seconds(81, 82, inside=False)
    _, changes, _ = run(frames)
    draft = changes[-1].draft
    assert draft.measured_seconds >= 60 and draft.review_priority == "high" and draft.policy_id == "P-1"


def test_s2_short_stay_has_no_dwell_and_no_incident():
    events, changes, _ = run(seconds(0, 10, inside=True) + seconds(11, 14, inside=False))
    assert "zone_dwell_threshold_exceeded" not in types(events) and changes == []


def test_s3_flicker_shorter_than_confirm_emits_nothing():
    frames = [(0.0, {1: False}), (1.0, {1: True}), (2.0, {1: False}), (3.0, {1: False})]
    events, _, _ = run(frames)
    assert types(events) == ["track_started", "track_ended"]


def test_exit_flicker_does_not_end_the_stay():
    frames = seconds(0, 5, inside=True) + [(6.0, {1: False}), (7.0, {1: True})] + seconds(8, 10, inside=True)
    events, _, _ = run(frames, zones=[zone(threshold=None)])
    assert types(events).count("zone_exit") == 1 and of(events, EventType.ZONE_EXIT)[0].timestamp == 10.0


def test_s3b_unobserved_frames_do_not_break_a_pending_run():
    frames = [(0.0, {1: True}), (1.0, {1: None}), (2.0, {1: True})] + seconds(3, 6, inside=True)
    events, _, _ = run(frames, zones=[zone(threshold=None)])
    assert of(events, EventType.ZONE_ENTRY)[0].timestamp == 0.0


def test_s4_track_lost_inside_exits_at_last_seen():
    frames = seconds(0, 10, inside=True) + [(t, {1: None}) for t in (11, 12, 13)]
    events, changes, _ = run(frames, zones=[zone(threshold=5.0)])
    exit_ = of(events, EventType.ZONE_EXIT)[0]
    assert exit_.attributes["reason"] == "track_lost" and exit_.timestamp == 10.0
    assert of(events, EventType.TRACK_ENDED)[0].attributes["reason"] == "track_lost"
    assert changes[-1].kind == "closed" and changes[-1].draft.end_seconds == 10.0


def test_s5_video_end_inside_closes_with_video_end():
    events, changes, _ = run(seconds(0, 40, inside=True))
    assert of(events, EventType.ZONE_EXIT)[0].attributes["reason"] == "video_end"
    assert of(events, EventType.TRACK_ENDED)[0].attributes["reason"] == "video_end"
    assert changes[-1].kind == "closed" and changes[-1].draft.status == "pending_analysis"


def test_entry_never_emitted_for_track_that_vanishes_while_pending():
    events, _, _ = run([(0.0, {1: True}), (1.0, {1: None}), (2.0, {1: None}), (3.0, {1: None})])
    assert "zone_entry" not in types(events)


def test_restricted_entry_then_upgrade_is_one_incident():
    frames = seconds(0, 40, inside=True) + seconds(41, 43, inside=False)
    events, changes, _ = run(frames, zones=[zone(threshold=30.0, alert_on_entry=True)])
    assert [c.kind for c in changes] == ["opened", "updated", "closed"]
    drafts = {id(c.draft) for c in changes}
    assert len(drafts) == 1
    draft = changes[-1].draft
    assert draft.rule_ids == ["restricted_entry", "prolonged_presence"]
    assert draft.title.startswith("Prolonged presence") and draft.review_priority == "medium"


def test_entry_only_zone_is_low_priority_and_entry_off_opens_nothing():
    frames = seconds(0, 5, inside=True) + seconds(6, 8, inside=False)
    _, changes, _ = run(frames, zones=[zone(threshold=None, alert_on_entry=True)])
    assert changes[-1].draft.review_priority == "low" and changes[-1].draft.policy_id == "P-3"
    _, none, _ = run(frames, zones=[zone(threshold=None, alert_on_entry=False)])
    assert none == []


def test_s7_two_tracks_and_two_stays_get_separate_incidents():
    frames = []
    for ts in range(0, 40):
        frames.append((float(ts), {1: True, 2: ts >= 10}))
    frames += seconds(40, 43, inside=False)
    frames = [(t, {**tracks, 1: tracks[1]}) for t, tracks in frames]
    frames += [(float(ts), {1: True}) for ts in range(44, 80)] + seconds(80, 83, inside=False)
    _, changes, _ = run(frames, zones=[zone(threshold=20.0)])
    closed = [c.draft for c in changes if c.kind == "closed"]
    keys = {(d.track_id, d.entry_event_id) for d in closed}
    assert len(closed) == len(keys) >= 3


def test_g2_dwell_crossed_while_exit_pending_is_dropped_when_exit_is_earlier():
    """Stay 0..10 s; the threshold (10.5) is only crossed on a later pending-exit frame, so no dwell."""
    frames = seconds(0, 10, inside=True) + [(10.0, {1: False})]
    frames = seconds(0, 9, inside=True) + [(10.0, {1: False}), (11.0, {1: False}), (12.0, {1: False})]
    events, _, _ = run(frames, zones=[zone(threshold=11.0)])
    exit_ = of(events, EventType.ZONE_EXIT)[0]
    assert exit_.timestamp == 10.0
    assert "zone_dwell_threshold_exceeded" not in types(events)  #Held dwell (11.0) is after the exit (10.0)


def test_g2_dwell_crossed_at_first_outside_frame_is_kept_and_ordered_before_exit():
    frames = seconds(0, 9, inside=True) + [(10.0, {1: False}), (11.0, {1: False}), (12.0, {1: False})]
    events, _, _ = run(frames, zones=[zone(threshold=10.0)])
    order = types(events)
    assert order.index("zone_dwell_threshold_exceeded") < order.index("zone_exit")
    assert of(events, EventType.ZONE_EXIT)[0].timestamp == 10.0 and [e.sequence for e in events] == [1, 2, 3, 4, 5]


def test_g2_dwell_held_and_emitted_when_track_returns():
    frames = seconds(0, 8, inside=True) + [(9.0, {1: False}), (10.0, {1: True}), (11.0, {1: True}), (12.0, {1: True})]
    frames += [(13.0, {1: False}), (14.0, {1: False})]
    events, _, _ = run(frames, zones=[zone(threshold=9.5)])
    dwell = of(events, EventType.ZONE_DWELL_THRESHOLD_EXCEEDED)
    assert len(dwell) == 1 and dwell[0].timestamp == 10.0


def test_policy_is_total():
    for rule in ("restricted_entry", "prolonged_presence", "weapon_candidate", "fire_or_smoke", "hazard_label",
                 "animal_presence"):
        for verdict in ("confirmed", "not_confirmed", "inconclusive", "unavailable"):
            priority, policy = priority_for(rule, measured=10, threshold=5, verdict=verdict, detector_confidence=0.6)
            assert priority in {"low", "medium", "high"} and policy.startswith("P-")


"""PROPERTIES (P-2 to P-7)-----------------------------------------------------------"""
steps = st.lists(st.sampled_from([True, False, None]), min_size=1, max_size=40)
scripts = st.lists(steps, min_size=1, max_size=3)  #One list of observations per track


def build_frames(per_track, fps):
    """Frames from per-track scripts. A track unseen for the lost timeout gets a new ID when it
    comes back, because trackers never reuse the ID of a dropped track."""
    length = max(len(s) for s in per_track)
    frames = [(round(i / fps, 3), {}) for i in range(length)]
    for base, script in enumerate(per_track, start=1):
        generation, last_seen = 0, None
        for i, value in enumerate(script):
            if value is None:
                continue
            if last_seen is not None and (i - last_seen) / fps >= 2.0:
                generation += 1
            last_seen = i
            frames[i][1][base * 100 + generation] = value
    return frames


@settings(max_examples=150, deadline=None)
@given(per_track=scripts, fps=st.sampled_from([1.0, 2.0, 5.0]), threshold=st.sampled_from([1.0, 3.0, 8.0, 20.0]))
def test_event_invariants_hold_for_random_scripts(per_track, fps, threshold):
    frames = build_frames(per_track, fps)
    events, _, _ = run(frames, zones=[zone(threshold=threshold)])
    #INV-2: sequence is 1..N and matches the sort key
    assert [e.sequence for e in events] == list(range(1, len(events) + 1))
    keys = [e.sort_key() for e in events]
    assert keys == sorted(keys)
    by_track: dict[int, list[EngineEvent]] = {}
    for event in events:
        by_track.setdefault(event.track_id, []).append(event)
    for track_events in by_track.values():
        kinds = [e.event_type for e in track_events]
        #INV-6: zone events lie between track_started and track_ended
        assert kinds[0] == EventType.TRACK_STARTED and kinds[-1] == EventType.TRACK_ENDED
        assert kinds.count(EventType.TRACK_STARTED) == kinds.count(EventType.TRACK_ENDED) == 1
        #INV-3: entries and exits alternate, starting with an entry; every entry gets an exit
        zone_kinds = [k for k in kinds if k in (EventType.ZONE_ENTRY, EventType.ZONE_EXIT)]
        assert zone_kinds == [EventType.ZONE_ENTRY, EventType.ZONE_EXIT] * (len(zone_kinds) // 2)
        entries = {e.event_id: e for e in track_events if e.event_type == EventType.ZONE_ENTRY}
        exits = [e for e in track_events if e.event_type == EventType.ZONE_EXIT]
        dwells = [e for e in track_events if e.event_type == EventType.ZONE_DWELL_THRESHOLD_EXCEEDED]
        #INV-4: at most one dwell per stay, strictly inside the stay, dwell_seconds >= threshold
        assert len({d.attributes["entry_event_id"] for d in dwells}) == len(dwells)
        for d in dwells:
            entry = entries[d.attributes["entry_event_id"]]
            exit_ = next(x for x in exits if x.attributes["entry_event_id"] == entry.event_id)
            assert entry.sequence < d.sequence < exit_.sequence
            assert d.attributes["dwell_seconds"] >= threshold
        #INV-5: stays shorter than the threshold have no dwell
        for x in exits:
            if x.attributes["dwell_seconds"] < threshold:
                assert all(d.attributes["entry_event_id"] != x.attributes["entry_event_id"] for d in dwells)


@settings(max_examples=60, deadline=None)
@given(per_track=scripts, fps=st.sampled_from([1.0, 5.0]))
def test_same_input_gives_same_events(per_track, fps):
    frames = build_frames(per_track, fps)
    def summary():
        events, changes, _ = run(frames)
        return ([(e.sequence, e.event_type, e.timestamp, e.track_id, e.attributes) for e in events],
                [(c.kind, c.draft.title, c.draft.review_priority) for c in changes])
    assert summary() == summary()


@settings(max_examples=100, deadline=None)
@given(per_track=scripts, fps=st.sampled_from([1.0, 5.0]), low=st.sampled_from([1.0, 3.0]), extra=st.sampled_from([1.0, 6.0, 30.0]))
def test_raising_threshold_never_adds_incidents(per_track, fps, low, extra):
    frames = build_frames(per_track, fps)
    def opened(threshold):
        _, changes, _ = run(frames, zones=[zone(threshold=threshold)])
        return sum(1 for c in changes if c.kind == "opened")
    assert opened(low + extra) <= opened(low)


@settings(max_examples=100, deadline=None)
@given(per_track=scripts, fps=st.sampled_from([1.0, 5.0]))
def test_at_most_one_incident_per_stay(per_track, fps):
    frames = build_frames(per_track, fps)
    _, changes, _ = run(frames, zones=[zone(threshold=2.0, alert_on_entry=True)])
    opened = [(c.draft.zone_id, c.draft.track_id, c.draft.entry_event_id) for c in changes if c.kind == "opened"]
    assert len(opened) == len(set(opened))
    closed = [c for c in changes if c.kind == "closed"]
    assert len(closed) == len(opened)  #Every opened incident is closed by the end of the run
