"""
#############################################################################
### Tests for evaluation metric math
###
### @file test_metrics.py
### @author MMSS model track
### @date 2026
#############################################################################

No model or dataset is needed. Run from the repository root:
backend/venv/Scripts/python.exe -m pytest ml/eval/tests
"""

#Native imports
import sys
from pathlib import Path

#Third-party imports
import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
import metrics  # noqa: E402  pylint: disable=wrong-import-position
import evaluate_detector as ev  # noqa: E402  pylint: disable=wrong-import-position


def test_iou_identical_disjoint_and_half():
    assert metrics.iou_xyxy((0, 0, 10, 10), (0, 0, 10, 10)) == 1.0
    assert metrics.iou_xyxy((0, 0, 10, 10), (20, 20, 30, 30)) == 0.0
    assert metrics.iou_xyxy((0, 0, 10, 10), (5, 0, 15, 10)) == pytest.approx(50 / 150)


def test_iou_degenerate_box_is_zero():
    assert metrics.iou_xyxy((5, 5, 5, 5), (5, 5, 5, 5)) == 0.0


def test_match_counts_tp_fp_fn():
    truths = [(0, 0, 10, 10), (100, 100, 110, 110)]
    dets = [((0, 0, 10, 10), 0.9), ((50, 50, 60, 60), 0.8)]
    assert metrics.match_detections(dets, truths) == metrics.Counts(tp=1, fp=1, fn=1)


def test_match_is_one_to_one():
    truths = [(0, 0, 10, 10)]
    dets = [((0, 0, 10, 10), 0.9), ((0, 0, 10, 10), 0.8)]
    assert metrics.match_detections(dets, truths) == metrics.Counts(tp=1, fp=1, fn=0)


def test_match_ignores_detections_below_threshold():
    truths = [(0, 0, 10, 10)]
    dets = [((0, 0, 10, 10), 0.3)]
    assert metrics.match_detections(dets, truths, min_confidence=0.4) == metrics.Counts(tp=0, fp=0, fn=1)


def test_match_respects_iou_threshold():
    truths = [(0, 0, 10, 10)]
    dets = [((6, 0, 16, 10), 0.9)]  # IoU 0.25
    assert metrics.match_detections(dets, truths, iou_threshold=0.5).tp == 0
    assert metrics.match_detections(dets, truths, iou_threshold=0.2).tp == 1


def test_precision_recall_values_and_undefined():
    c = metrics.Counts(tp=8, fp=2, fn=8)
    assert metrics.precision(c) == pytest.approx(0.8)
    assert metrics.recall(c) == pytest.approx(0.5)
    assert metrics.precision(metrics.Counts(tp=0, fp=0, fn=3)) is None
    assert metrics.recall(metrics.Counts(tp=0, fp=2, fn=0)) is None


def test_counts_add():
    assert metrics.Counts(1, 2, 3) + metrics.Counts(4, 5, 6) == metrics.Counts(5, 7, 9)


def test_group_events_merges_close_detections():
    assert metrics.group_events([], 3.0) == 0
    assert metrics.group_events([1.0, 2.0, 3.5], 3.0) == 1
    assert metrics.group_events([1.0, 10.0, 11.0, 30.0], 3.0) == 3
    assert metrics.group_events([30.0, 1.0, 10.0], 3.0) == 3  # unsorted input


def test_false_alarms_per_hour():
    assert metrics.false_alarms_per_hour(6, 1800.0) == pytest.approx(12.0)
    assert metrics.false_alarms_per_hour(0, 3600.0) == 0.0
    assert metrics.false_alarms_per_hour(3, 0.0) is None


def test_format_rate():
    assert metrics.format_rate(None) == "n/a"
    assert metrics.format_rate(0.5) == "0.500"


def test_missing_directory_gives_clear_error_not_traceback(tmp_path, capsys):
    code = ev.main(["--adapter", "weapons", "--labeled-dir", str(tmp_path / "missing")])
    assert code == 2
    assert "Labeled directory not found" in capsys.readouterr().err


def test_empty_directory_gives_clear_error(tmp_path, capsys, monkeypatch):
    monkeypatch.chdir(tmp_path)  # the script changes into backend/; restore afterwards
    code = ev.main(["--adapter", "weapons", "--labeled-dir", str(tmp_path)])
    # The detector is built before data is read, so either message is an actionable, traceback-free error.
    assert code == 2
    assert "error:" in capsys.readouterr().err


def test_no_mode_given(capsys):
    assert ev.main(["--adapter", "weapons"]) == 2
    assert "--labeled-dir" in capsys.readouterr().err