"""
#############################################################################
### Perception tests
###
### @file test_perception.py
### @author Sebastian Russo
### @date 2026
#############################################################################

Detector bank (schedules, class-wise NMS, thresholds, availability), the fake
detector/tracker, ByteTrack adapter rules and the registry binding of the RF-DETR adapter.
"""

#Native imports
from pathlib import Path

#Third-party imports
import numpy as np
import pytest

#Other files imports
from src.models.enums import ObjectGroup
from src.models.registry import FORBIDDEN_CLASS_NAMES, is_valid_class
from src.perception.bank import DetectorBank, class_wise_nms, iou
from src.perception.fake import FakeDetector, PassthroughTracker
from src.perception.rfdetr_adapter import COCO_TO_REGISTRY, RFDetrCocoAdapter
from src.perception.tracking import ByteTrackAdapter
from src.perception.types import Detection
from src.redaction.types import PixelBox

IMG = np.zeros((100, 200, 3), dtype=np.uint8)


def det(x1, conf=0.9, cls="person", group=ObjectGroup.PERSON, name="general", track=None):
    return Detection(PixelBox(x1, 10, x1 + 40, 90), conf, cls, group, name, track)


def test_registry_binding_only_allows_registered_classes():
    for name, (group, cls) in COCO_TO_REGISTRY.items():
        assert is_valid_class(group, cls), name
        assert cls not in FORBIDDEN_CLASS_NAMES
    assert COCO_TO_REGISTRY["knife"][0] == ObjectGroup.BLADED_CANDIDATE  #A candidate about an object, never a person


def test_adapter_without_weights_is_unavailable_and_never_raises(tmp_path):
    adapter = RFDetrCocoAdapter("general", "rfdetr-nano", tmp_path / "missing.pth", [ObjectGroup.PERSON])
    assert adapter.available is False and adapter.reason == "weights file not found"
    assert adapter.detect(IMG, 0, 0.4) == []
    unknown = RFDetrCocoAdapter("general", "yolo-something", tmp_path / "x.pth", [ObjectGroup.PERSON])
    assert unknown.available is False and "unknown model" in unknown.reason


def test_nms_keeps_best_of_overlapping_same_class_only():
    kept = class_wise_nms([det(10, 0.6), det(12, 0.9), det(12, 0.8, cls="knife", group=ObjectGroup.BLADED_CANDIDATE)])
    assert sorted((d.class_name, d.confidence) for d in kept) == [("knife", 0.8), ("person", 0.9)]
    assert iou(PixelBox(0, 0, 10, 10), PixelBox(20, 20, 30, 30)) == 0.0


def test_merge_applies_group_thresholds():
    merged = DetectorBank.merge([det(10, 0.45), det(100, 0.7)], 0.4, {"person": 0.6})
    assert [d.box.x1 for d in merged] == [100]


def test_schedule_runs_adapter_every_n_frames_without_ghosts():
    adapter = FakeDetector({0: [{"box": [0, 0, 10, 10]}], 1: [{"box": [0, 0, 10, 10]}], 2: [{"box": [0, 0, 10, 10]}]},
                           name="slow", every_n_frames=2)
    bank = DetectorBank([adapter])
    counts = [len(bank.detect_redacted(IMG, k, k, 0.4)) for k in range(3)]
    assert counts == [1, 0, 1]  #Frame 1 is skipped and nothing from frame 0 is reused


def test_only_general_sees_the_raw_frame():
    general = FakeDetector({0: [{"box": [0, 0, 10, 10]}]}, name="general")
    other = FakeDetector({0: [{"box": [20, 0, 30, 10]}]}, name="signs")
    bank = DetectorBank([general, other])
    assert [d.source_detector for d in bank.detect_raw(IMG, 0, 0, 0.4)] == ["general"]
    assert [d.source_detector for d in bank.detect_redacted(IMG, 0, 0, 0.4)] == ["signs"]


def test_passthrough_tracker_drops_untracked():
    out = PassthroughTracker().update([det(0, track=5), det(50)], 0)
    assert [d.track_id for d in out] == [5]


def test_bytetrack_ids_are_sequential_per_run_and_pending_are_dropped():
    tracker = ByteTrackAdapter(5.0, 0.4, 2.0)
    first = tracker.update([det(10), det(100)], 0)
    assert first == []  #Not confirmed yet (needs two consecutive frames)
    second = tracker.update([det(12), det(100)], 1)
    assert sorted(d.track_id for d in second) == [1, 2]
    fresh = ByteTrackAdapter(5.0, 0.4, 2.0)  #A new run restarts the numbering
    fresh.update([det(10)], 0)
    assert [d.track_id for d in fresh.update([det(12)], 1)] == [1]


def test_bytetrack_keeps_groups_apart():
    tracker = ByteTrackAdapter(5.0, 0.4, 2.0)
    for frame in range(2):
        out = tracker.update([det(10), det(100, cls="car", group=ObjectGroup.VEHICLE)], frame)
    assert {d.object_group for d in out} == {ObjectGroup.PERSON, ObjectGroup.VEHICLE}
    assert len({d.track_id for d in out}) == 2


@pytest.mark.slow
def test_real_rfdetr_nano_loads_and_returns_registry_classes():
    weights = Path("models/rf-detr-nano.pth")
    if not weights.is_file():
        pytest.skip("run python scripts/download_weights.py --dest models --detector")
    adapter = RFDetrCocoAdapter("general", "rfdetr-nano", weights, [ObjectGroup.PERSON, ObjectGroup.VEHICLE])
    noise = np.random.default_rng(0).integers(0, 255, (360, 640, 3), dtype=np.uint8)
    for d in adapter.detect(noise, 0, 0.3):
        assert d.object_group in (ObjectGroup.PERSON, ObjectGroup.VEHICLE) and is_valid_class(d.object_group, d.class_name)
