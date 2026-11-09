"""
#############################################################################
### Phase 5 logic tests
###
### @file test_phase5_logic.py
### @author Sebastian Russo
### @date 2026
#############################################################################

k-of-m confirmation (P-16), association (P-17), candidate events and incident rules
(scenarios S-11, S-13, S-16, S-17, S-18), policy totality (P-18), wording of titles and
templates, and the specialist adapter with a fake model.
"""

#Native imports
import json
from itertools import count

#Third-party imports
import numpy as np
import pytest
from hypothesis import given, settings, strategies as st

from src.agents import candidates, templates
from src.events.engine import CandidateObs, EngineConfig, EventEngine
from src.incidents.policy import priority_for
from src.incidents.rules import CANDIDATE_TITLES, CandidateIncidentRules, candidate_title
from src.llm.grounding import find_prohibited
from src.models.enums import ObjectGroup
from src.perception.association import (
    MIN_INSIDE_SHARE, attach_host, candidate_key, center_key, inside_share, overlapping_person,
)
from src.perception.confirmation import Confirmer
from src.perception.specialist_adapter import Predictor, SpecialistAdapter
from src.redaction.types import PixelBox


"""CONFIRMATION (P-16)-----------------------------------------------------------"""
@settings(max_examples=200)
@given(hits=st.lists(st.booleans(), min_size=1, max_size=60), k=st.integers(1, 4), extra=st.integers(0, 3))
def test_p16_a_candidate_exists_only_after_k_hits_in_some_window_of_m(hits, k, extra):
    m = k + extra
    confirmer = Confirmer(k=k, m=m, clear_after_seconds=1000.0)
    detected_at = None
    for index, seen in enumerate(hits):
        for t in confirmer.update(float(index), {"x"} if seen else set()):
            if t.kind == "detected":
                detected_at = index
                assert sum(hits[max(0, index - m + 1): index + 1]) >= k  #Only after k hits within m frames
    first_window = next((i for i in range(len(hits)) if sum(hits[max(0, i - m + 1): i + 1]) >= k), None)
    assert detected_at == first_window  #...and as soon as such a window exists


def test_s13_one_hit_in_five_never_confirms():
    confirmer = Confirmer(k=3, m=5)
    events = []
    for i in range(50):
        events += confirmer.update(float(i), {"firearm_candidate:1"} if i % 5 == 0 else set())
    assert events == []


def test_confirm_then_clear_after_absence_reports_last_seen_time():
    confirmer = Confirmer(k=3, m=5, clear_after_seconds=3.0)
    out = []
    for i in range(6):
        out += confirmer.update(float(i), {"fire:a"})
    assert [t.kind for t in out] == ["detected"] and out[0].timestamp == 2.0
    for i in range(6, 12):
        out += confirmer.update(float(i), set())
    assert [t.kind for t in out] == ["detected", "cleared"]
    assert out[1].timestamp == 5.0 and out[1].reason == "absent"  #Cleared at the last time it was seen


def test_finish_clears_with_run_ended():
    confirmer = Confirmer(k=2, m=3)
    confirmer.update(0.0, {"smoke:a"})
    confirmer.update(1.0, {"smoke:a"})
    cleared = confirmer.finish()
    assert [(t.kind, t.timestamp, t.reason) for t in cleared] == [("cleared", 1.0, "run_ended")]


def test_scheduled_group_is_counted_only_when_it_ran():
    """A sign detector that runs every 5th frame confirms after 3 runs, and is not cleared between runs."""
    confirmer = Confirmer(k=3, m=5, clear_after_seconds=3.0)
    out = []
    for frame in range(0, 40):
        ran = frame % 5 == 0
        out += confirmer.update(frame * 0.2, {"hazard_label:x"} if ran and frame < 15 else set(),
                                {"hazard_label"} if ran else set())
    kinds = [(t.kind, round(t.timestamp, 1)) for t in out]
    assert kinds[0] == ("detected", 2.0)  #Third run at frame 10
    assert kinds[1][0] == "cleared"


"""ASSOCIATION (P-17)-----------------------------------------------------------"""
boxes = st.builds(
    lambda x, y, w, h: PixelBox(x, y, x + w, y + h),
    st.floats(0, 100), st.floats(0, 100), st.floats(5, 80), st.floats(5, 80))


@settings(max_examples=200)
@given(label=boxes, hosts=st.lists(boxes, min_size=0, max_size=5))
def test_p17_attached_iff_share_reaches_threshold_and_best_host_wins(label, hosts):
    candidates_ = [(i, h, 0.5) for i, h in enumerate(hosts)]
    chosen = attach_host(label, candidates_)
    shares = [inside_share(label, h) for h in hosts]
    if not shares or max(shares) < MIN_INSIDE_SHARE:
        assert chosen is None
    else:
        assert chosen is not None and shares[chosen] == max(shares)


def test_overlap_names_the_largest_overlap_only():
    candidate = PixelBox(10, 10, 30, 30)
    assert overlapping_person(candidate, [(4, PixelBox(25, 25, 80, 80)), (9, PixelBox(12, 12, 60, 60))]) == 9
    assert overlapping_person(candidate, [(4, PixelBox(200, 200, 260, 260))]) is None


def test_candidate_keys_are_stable_for_static_objects():
    a = PixelBox(100, 100, 120, 120)
    b = PixelBox(101, 100, 121, 121)  #Same object, tiny jitter
    assert candidate_key("fire", "flame", None, a, 1000, 1000) == candidate_key("fire", "flame", None, b, 1000, 1000)
    assert candidate_key("firearm_candidate", "handgun", 7, a, 1000, 1000) == "firearm_candidate:7"
    assert center_key(PixelBox(0, 0, 10, 10), 100, 100) == "1:1"  #Center (5, 5) of a 100 px frame, 20 cells


"""CANDIDATE EVENTS AND INCIDENTS (S-11, S-16, S-17, S-18)-----------------------------------------------------------"""
def run_candidates(frames, config=None, evaluated=None):
    ids = count(1)
    engine = EventEngine([], config or EngineConfig(), id_factory=lambda p: f"{p}_{next(ids):026d}")
    rules = CandidateIncidentRules()
    events, changes = [], []
    for number, (ts, cands) in enumerate(frames):
        for event in engine.process_frame(number, ts, [], cands, evaluated):
            events.append(event)
            changes += rules.process(event)
    for event in engine.finish():
        events.append(event)
        changes += rules.process(event)
    return events, changes


def cand(group, cls, conf=0.8, track=None, key=None, attached=None, overlap=None):
    return CandidateObs(key=key or f"{group}:{track if track is not None else cls}", object_group=group,
                        class_name=cls, confidence=conf, track_id=track, detector="x",
                        attached_to=attached, overlaps_track_id=overlap)


def test_s11_animal_gives_one_low_priority_incident():
    frames = [(i * 0.2, [cand("animal", "dog", track=3)]) for i in range(12)]
    events, changes = run_candidates(frames)
    assert [e.event_type.value for e in events] == ["candidate_detected", "candidate_cleared"]
    assert [c.kind for c in changes] == ["opened", "closed"]
    draft = changes[-1].draft
    assert draft.primary_rule == "animal_presence" and draft.title == "Animal detected: dog"
    assert (draft.review_priority, draft.policy_id) == ("low", "P-11")
    assert events[0].attributes["confirmations"] == 3 and events[0].attributes["window"] == 5
    assert events[1].attributes["reason"] == "run_ended" and draft.status == "pending_analysis"


def test_s13_a_single_noisy_frame_makes_no_incident():
    frames = [(i * 0.2, [cand("firearm_candidate", "handgun", track=1)] if i % 5 == 0 else []) for i in range(40)]
    events, changes = run_candidates(frames)
    assert events == [] and changes == []


def test_s16_smoke_for_five_seconds_is_medium_without_verification():
    frames = [(i * 0.5, [cand("smoke", "smoke", key="smoke:smoke:5:5")]) for i in range(11)]
    _, changes = run_candidates(frames)
    draft = changes[-1].draft
    assert draft.primary_rule == "fire_or_smoke" and draft.title == "Smoke-like region"
    assert (draft.review_priority, draft.policy_id) == ("medium", "P-8")


def test_s17_radioactive_label_on_a_drum_is_medium_and_titled_with_the_host():
    host = {"class_name": "drum", "confidence": 0.77, "bounding_box": {"x1": 0, "y1": 0, "x2": 9, "y2": 9}}
    frames = [(i * 1.0, [cand("hazard_label", "radioactive", key="hazard_label:radioactive:3:3", attached=host)])
              for i in range(5)]
    events, changes = run_candidates(frames, evaluated={"hazard_label"})
    draft = changes[-1].draft
    assert draft.title == "Hazard label: radioactive on drum"
    assert (draft.review_priority, draft.policy_id) == ("medium", "P-9")
    assert events[0].attributes["attached_to"]["class_name"] == "drum"


def test_s18_flammable_label_without_host_is_low():
    frames = [(i * 1.0, [cand("hazard_label", "flammable", key="hazard_label:flammable:3:3")]) for i in range(5)]
    _, changes = run_candidates(frames)
    draft = changes[-1].draft
    assert draft.title == "Hazard label: flammable"
    assert (draft.review_priority, draft.policy_id) == ("low", "P-10")


def test_weapon_overlap_is_a_position_fact_on_the_event_only():
    frames = [(i * 0.2, [cand("bladed_candidate", "knife", conf=0.7, track=5, overlap=2)]) for i in range(6)]
    events, changes = run_candidates(frames)
    assert events[0].attributes["overlaps_track_id"] == 2
    draft = changes[-1].draft
    assert draft.title == "Possible bladed object" and (draft.review_priority, draft.policy_id) == ("medium", "P-5")
    text = candidates.behavior_text(
        __import__("src.investigation.views", fromlist=["RuleView"]).RuleView(
            rule_id="weapon_candidate", object_group="bladed_candidate", class_name="knife", peak_confidence=0.7),
        [__import__("src.investigation.views", fromlist=["EventView"]).EventView(
            event_id="evt_" + "1" * 26, event_type="candidate_detected", timestamp=1.0, display_time="00:01.0",
            frame_number=5, confidence=0.7, attributes={"overlaps_track_id": 2}),
         __import__("src.investigation.views", fromlist=["EventView"]).EventView(
             event_id="evt_" + "2" * 26, event_type="candidate_cleared", timestamp=3.0, display_time="00:03.0",
             frame_number=15, confidence=0.7, attributes={"reason": "absent"})], 5)
    assert "overlapping the box of anonymous track #2" in text
    for banned in ("held by", "carried by", "holding", "carrying", "armed"):
        assert banned not in text


def test_candidate_events_are_numbered_in_sort_order():
    frames = [(i * 0.2, [cand("smoke", "smoke", key="smoke:smoke:1:1"), cand("fire", "flame", key="fire:flame:2:2")])
              for i in range(8)]
    events, _ = run_candidates(frames)
    assert [e.sequence for e in events] == list(range(1, len(events) + 1))
    keys = [e.sort_key() for e in events]
    assert keys == sorted(keys)


"""POLICY (P-18)-----------------------------------------------------------"""
RANK = {"low": 0, "medium": 1, "high": 2}
RULES = ["restricted_entry", "prolonged_presence", "weapon_candidate", "fire_or_smoke", "hazard_label", "animal_presence"]


@settings(max_examples=200)
@given(rule=st.sampled_from(RULES), confidence=st.floats(0, 1), label=st.sampled_from(
    [None, "radioactive", "biohazard", "flammable", "generic_warning"]),
    measured=st.floats(0, 500), threshold=st.floats(1, 200))
def test_p18_policy_is_total_and_a_not_confirmed_verdict_never_exceeds_inconclusive(rule, confidence, label, measured, threshold):
    results = {}
    for verdict in ("confirmed", "not_confirmed", "inconclusive", "unavailable"):
        priority, policy = priority_for(rule, measured=measured, threshold=threshold, verdict=verdict,
                                        detector_confidence=confidence, label_class=label)
        assert priority in RANK and policy.startswith("P-")
        results[verdict] = priority
    assert RANK[results["not_confirmed"]] <= RANK[results["inconclusive"]]


@pytest.mark.parametrize("rule,kwargs,expected", [
    ("weapon_candidate", dict(verdict="confirmed", detector_confidence=0.7), ("high", "P-4")),
    ("weapon_candidate", dict(verdict="confirmed", detector_confidence=0.49), ("medium", "P-5")),
    ("weapon_candidate", dict(verdict="inconclusive"), ("medium", "P-5")),
    ("weapon_candidate", dict(verdict="not_confirmed"), ("low", "P-6")),
    ("fire_or_smoke", dict(verdict="confirmed"), ("high", "P-7")),
    ("fire_or_smoke", dict(verdict="unavailable"), ("medium", "P-8")),
    ("hazard_label", dict(label_class="biohazard"), ("medium", "P-9")),
    ("hazard_label", dict(label_class="flammable"), ("low", "P-10")),
    ("animal_presence", dict(), ("low", "P-11")),
])
def test_policy_table_rows(rule, kwargs, expected):
    assert priority_for(rule, **kwargs) == expected


"""WORDING-----------------------------------------------------------"""
def test_titles_and_candidate_templates_contain_no_prohibited_term():
    strings = list(CANDIDATE_TITLES.values()) + [
        candidate_title("hazard_label", c, h) for c in ("radioactive", "compressed_gas") for h in (None, "gas_cylinder")
    ] + [candidate_title("animal", "dog")]
    strings += [v for k, v in vars(templates).items() if k.isupper() and isinstance(v, str)]
    strings += list(templates.OBJECT_PHRASES.values()) + list(templates.CANDIDATE_RULE_LABELS.values())
    for text in strings:
        assert find_prohibited(text.replace("does not indicate intent", "")) == [], text
    #Weapon-like wording describes an object, never a person
    assert candidate_title("firearm_candidate", "handgun") == "Possible firearm-like object"
    assert candidate_title("blunt_candidate", "bat") == "Possible blunt object"
    assert candidate_title("fire", "flame") == "Flame-like region"


def test_b53_a_zone_can_list_animal_and_then_applies_to_animals():
    from src.events.engine import TrackObs, ZoneSpec  # pylint: disable=import-outside-toplevel
    from src.zones.geometry import build_polygon  # pylint: disable=import-outside-toplevel
    zone = ZoneSpec("zon_" + "0" * 26, "Yard", build_polygon([(0.2, 0.2), (0.8, 0.2), (0.8, 0.8), (0.2, 0.8)]),
                    frozenset({"animal"}))
    engine = EventEngine([zone], EngineConfig(), id_factory=lambda p: f"{p}_{p}")
    events = []
    for i in range(5):
        events += engine.process_frame(i, i * 0.2, [
            TrackObs(1, "animal", "dog", 0.9, (0.5, 0.5)), TrackObs(2, "person", "person", 0.9, (0.5, 0.5))])
    events += engine.finish()
    entries = [e for e in events if e.event_type.value == "zone_entry"]
    assert [(e.track_id, e.object_group) for e in entries] == [(1, "animal")]  #The person is outside this zone's groups


"""REGISTRY (B5.1)-----------------------------------------------------------"""
def test_faces_and_plates_can_never_be_detections():
    from pydantic import ValidationError  # pylint: disable=import-outside-toplevel
    from src.models.detection import DetectionItem  # pylint: disable=import-outside-toplevel
    from src.models.registry import CLASS_REGISTRY, FORBIDDEN_CLASS_NAMES  # pylint: disable=import-outside-toplevel
    box = {"x1": 0, "y1": 0, "x2": 10, "y2": 10}
    for name in sorted(FORBIDDEN_CLASS_NAMES):
        for group in ObjectGroup:
            with pytest.raises(ValidationError):
                DetectionItem(object_group=group, class_name=name, confidence=0.9, bounding_box=box,
                              source_detector="x")
    assert not any(c in FORBIDDEN_CLASS_NAMES for classes in CLASS_REGISTRY.values() for c in classes)
    assert all(g.endswith("_candidate") for g in (g.value for g in ObjectGroup) if g.startswith(("firearm", "bladed", "blunt")))


"""SPECIALIST ADAPTER-----------------------------------------------------------"""
class FakePredictor(Predictor):
    def __init__(self, rows):
        self.rows, self.calls = rows, []

    def predict(self, rgb, threshold):
        self.calls.append(rgb.shape)
        return self.rows


def make_adapter(tmp_path, rows, person_gated=False, classes=("handgun", "knife", "face")):
    weights = tmp_path / "w.pth"
    weights.write_bytes(b"x")
    classes_file = tmp_path / "c.json"
    classes_file.write_text(json.dumps(list(classes)))
    mapping = {"handgun": "firearm_candidate", "knife": "bladed_candidate"}
    return SpecialistAdapter("weapons", "rfdetr-small", weights, classes_file, mapping, person_gated=person_gated,
                             loader=lambda: FakePredictor(rows), inference_max_width=200)


def test_specialist_adapter_is_unavailable_without_weights_or_with_unregistered_classes(tmp_path):
    missing = SpecialistAdapter("w", "rfdetr-small", tmp_path / "no.pth", tmp_path / "no.json",
                                {"handgun": "firearm_candidate"})
    assert missing.available is False and missing.reason == "weights not installed"
    assert missing.detect(np.zeros((10, 10, 3), np.uint8), 0, 0.4) == []
    weights = tmp_path / "w.pth"
    weights.write_bytes(b"x")
    classes = tmp_path / "c.json"
    classes.write_text("[]")
    bad = SpecialistAdapter("w", "rfdetr-small", weights, classes, {"face": "firearm_candidate"})
    assert bad.available is False and "face" in bad.reason  #Faces can never be registered as a class


def test_specialist_adapter_full_frame_scales_boxes_back(tmp_path):
    adapter = make_adapter(tmp_path, [((20.0, 10.0, 60.0, 40.0), 0.9, 0), ((1.0, 1.0, 5.0, 5.0), 0.9, 2)])
    image = np.zeros((200, 400, 3), np.uint8)  #Scale 0.5 for width 200
    found = adapter.detect(image, 0, 0.4)
    assert len(found) == 1  #Class 2 ("face") is not mapped and is dropped
    d = found[0]
    assert (d.class_name, d.object_group) == ("handgun", ObjectGroup.FIREARM_CANDIDATE) and d.source_detector == "weapons"
    assert (d.box.x1, d.box.y1, d.box.x2, d.box.y2) == (40.0, 20.0, 120.0, 80.0)


def test_person_gated_mode_crops_each_person_and_maps_boxes_back(tmp_path):
    adapter = make_adapter(tmp_path, [((10.0, 10.0, 30.0, 30.0), 0.8, 1)], person_gated=True)
    image = np.zeros((300, 400, 3), np.uint8)
    people = [PixelBox(100, 100, 180, 260)]
    found = adapter.detect(image, 0, 0.4, person_boxes=people)
    assert len(found) == 1 and found[0].class_name == "knife"
    crop_x1 = int(100 - 80 * 0.25)  #80 px wide person, 25% padding
    assert found[0].box.x1 >= crop_x1  #Mapped back into full-frame coordinates
    assert len(adapter._predictor.calls) == 1  # pylint: disable=protected-access  #One crop for one person
    none = adapter.detect(image, 0, 0.4, person_boxes=[])  #No people: full-frame pass
    assert len(none) == 1 and len(adapter._predictor.calls) == 2  # pylint: disable=protected-access


def test_many_people_fall_back_to_a_full_frame_pass(tmp_path):
    adapter = make_adapter(tmp_path, [], person_gated=True)
    people = [PixelBox(i * 20, 0, i * 20 + 15, 40) for i in range(12)]
    adapter.detect(np.zeros((100, 400, 3), np.uint8), 0, 0.4, person_boxes=people)
    assert len(adapter._predictor.calls) == 1  # pylint: disable=protected-access
