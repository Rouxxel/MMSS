"""
#############################################################################
### Redaction and sampling tests
###
### @file test_redaction_and_sampling.py
### @author Sebastian Russo
### @date 2026
#############################################################################

Pixelation (P-15), hold frames, plate fallback, RedactedFrame enforcement, the
constructor scan, and frame sampling (P-1).
"""

#Native imports
import ast
from pathlib import Path

#Third-party imports
import numpy as np
import pytest
from hypothesis import given, strategies as st

#Other files imports
from src.redaction.hold import HoldBuffer
from src.redaction.pixelate import expand_box, pixelate_boxes
from src.redaction.plates import lower_bands
from src.redaction.redactor import FakeRedactor
from src.redaction.types import PixelBox, RedactedFrame, require_redacted
from src.resources.storage import frame_store
from src.video.source import Frame, SyntheticVideoSource, expected_sampled_frames, sampling_step

SRC = Path(__file__).resolve().parents[2] / "src"


def noisy(width=200, height=120, seed=1) -> np.ndarray:
    return np.random.default_rng(seed).integers(0, 255, (height, width, 3), dtype=np.uint8)


def frame_of(image: np.ndarray, number=0) -> Frame:
    return Frame(number, number / 10.0, image)


"""PIXELATION-----------------------------------------------------------"""
def test_pixelation_changes_inside_only_and_keeps_shape():
    image = noisy()
    original = image.copy()
    box = PixelBox(60, 30, 100, 70)
    pixelate_boxes(image, [box], padding=0.25)
    x1, y1, x2, y2 = expand_box(box, 0.25, 200, 120)
    mask = np.zeros(image.shape[:2], dtype=bool)
    mask[y1:y2, x1:x2] = True
    assert image.shape == original.shape
    assert np.array_equal(image[~mask], original[~mask])
    assert not np.array_equal(image[mask], original[mask])
    assert image[mask].var() < original[mask].var() * 0.5  #Detail is gone (not a light blur)


@given(
    x1=st.integers(-50, 250), y1=st.integers(-50, 150), w=st.integers(1, 120), h=st.integers(1, 120),
    pad=st.floats(0.0, 0.6),
)
def test_p15_only_padded_box_changes(x1, y1, w, h, pad):
    image = noisy(seed=3)
    original = image.copy()
    box = PixelBox(x1, y1, x1 + w, y1 + h)
    pixelate_boxes(image, [box], pad)
    ex1, ey1, ex2, ey2 = expand_box(box, pad, 200, 120)
    mask = np.zeros(image.shape[:2], dtype=bool)
    if ex2 > ex1 and ey2 > ey1:
        mask[ey1:ey2, ex1:ex2] = True
    assert image.shape == original.shape
    assert np.array_equal(image[~mask], original[~mask])


def test_boxes_near_edges_are_clipped():
    assert expand_box(PixelBox(-10, -10, 20, 20), 0.5, 100, 100)[:2] == (0, 0)
    x1, y1, x2, y2 = expand_box(PixelBox(80, 80, 140, 140), 0.5, 100, 100)
    assert x2 == 100 and y2 == 100


def test_fake_redactor_does_not_touch_caller_buffer():
    image = noisy()
    before = image.copy()
    result = FakeRedactor(lambda n: ([PixelBox(10, 10, 60, 60)], [])).apply(frame_of(image))
    assert np.array_equal(image, before)
    assert not np.array_equal(result.frame.image, before)
    assert result.faces == 1 and result.plates == 0


def test_hold_frames_keep_blurring_after_a_miss():
    face = PixelBox(10, 10, 60, 60)
    script = {0: [face], 1: [], 2: [], 3: [], 4: []}
    redactor = FakeRedactor(lambda n: (script[n], []), hold_frames=3)
    for n in range(4):  #Frames 1..3 are misses but still blurred
        image = noisy()
        out = redactor.apply(frame_of(image, n)).frame.image
        assert out[10:60, 10:60].var() < image[10:60, 10:60].var() * 0.5, f"frame {n}"
    image = noisy()
    out = redactor.apply(frame_of(image, 4)).frame.image  #Held boxes have expired
    assert np.array_equal(out, image)


def test_hold_buffer_expires():
    hold = HoldBuffer(2)
    box = PixelBox(0, 0, 1, 1)
    assert hold.merge([box]) == [box]
    assert hold.merge([]) == [box]
    assert hold.merge([]) == [box]
    assert hold.merge([]) == []


def test_plate_fallback_blurs_lower_band_of_vehicles():
    band = lower_bands([PixelBox(0, 0, 100, 100)])[0]
    assert (band.y2, band.x1, band.x2) == (100, 0, 100)
    assert band.y1 == pytest.approx(55.0)


"""TYPE ENFORCEMENT-----------------------------------------------------------"""
def test_redacted_frame_cannot_be_constructed_directly():
    with pytest.raises(TypeError):
        RedactedFrame(noisy(), 0, 0.0)


@pytest.mark.parametrize("call", [
    lambda raw: frame_store.save_frame("ses_" + "0" * 26, "run_" + "0" * 26, raw),
    lambda raw: frame_store.encode_jpeg(raw),
    lambda raw: frame_store.write_evidence("ses_" + "0" * 26, "run_" + "0" * 26, raw, 1),
    lambda raw: frame_store.crop_jpeg(raw, PixelBox(0, 0, 10, 10)),
    require_redacted,
])
def test_writers_reject_raw_arrays_and_frames(call):
    with pytest.raises(TypeError):
        call(noisy())
    with pytest.raises(TypeError):
        call(frame_of(noisy()))


def test_redacted_frame_constructed_only_inside_redaction_package():
    offenders = []
    for path in SRC.rglob("*.py"):
        if "redaction" in path.relative_to(SRC).parts[:1]:
            continue
        tree = ast.parse(path.read_text(encoding="utf-8"))
        for node in ast.walk(tree):
            if isinstance(node, ast.Call) and getattr(node.func, "id", getattr(node.func, "attr", "")) == "RedactedFrame":
                offenders.append(str(path))
    assert offenders == []


"""SAMPLING (P-1)-----------------------------------------------------------"""
@given(fps=st.floats(1, 120), count=st.integers(1, 400), sampling=st.floats(0.1, 200))
def test_p1_sampled_frames_increase_from_zero(fps, count, sampling):
    source = SyntheticVideoSource(fps=fps, width=4, height=4, frame_count=count)
    frames = list(source.frames(sampling))
    numbers = [f.frame_number for f in frames]
    assert numbers[0] == 0
    assert numbers == sorted(set(numbers))
    assert all(a.timestamp_seconds <= b.timestamp_seconds for a, b in zip(frames, frames[1:]))
    assert len(frames) == expected_sampled_frames(count, sampling_step(fps, sampling))


def test_sampling_step_is_clamped():
    assert sampling_step(30, 5) == 6
    assert sampling_step(30, 1000) == 1
    assert sampling_step(30, 0.01) == 60  #Clamped to 0.5 fps
