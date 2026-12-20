"""
#############################################################################
### Redacted transcode tests
###
### @file test_transcode.py
### @author Sebastian Russo
### @date 2026
#############################################################################

The redacted transcode pixelates every frame, keeps the rest of the picture,
writes WebM/VP8 with the source's frame count and duration, and fails closed.
"""

#Native imports
from pathlib import Path

#Third-party imports
import cv2
import numpy as np
import pytest

#Other files imports
from src.perception.fake import FakeDetector
from src.redaction.redactor import FakeRedactor, Redactor
from src.redaction.types import PixelBox
from src.video.transcode import TranscodeError, redacted_transcode

FPS = 10.0
WIDTH, HEIGHT, FRAMES = 160, 120, 20
FACE = PixelBox(48, 32, 96, 80)
CODEC_MARGIN = 16  #VP8 macroblocks next to the box may change slightly
OUTSIDE_TOLERANCE = 6.0  #Mean absolute difference allowed outside the box (lossy codec)


class FixedFaceDetector:
    """Fake face detector: the same box in every frame."""

    def detect(self, image: np.ndarray) -> list[PixelBox]:
        return [FACE]


def _source_frame(number: int) -> np.ndarray:
    """Smooth gradient background with a high-detail square where the face is."""
    xs = np.linspace(0, 200, WIDTH, dtype=np.float32)
    image = np.repeat(np.repeat(xs[None, :, None], HEIGHT, axis=0), 3, axis=2).astype(np.uint8)
    image[:, :, 1] = (number * 5) % 255
    checker = ((np.indices((48, 48)).sum(axis=0) // 4) % 2 * 255).astype(np.uint8)
    image[32:80, 48:96] = checker[:, :, None]
    return image


@pytest.fixture
def source(tmp_path: Path) -> Path:
    path = tmp_path / "source.mp4"
    writer = cv2.VideoWriter(str(path), cv2.VideoWriter_fourcc(*"mp4v"), FPS, (WIDTH, HEIGHT))
    assert writer.isOpened()
    for number in range(FRAMES):
        writer.write(_source_frame(number))
    writer.release()
    return path


def _read_all(path: Path) -> tuple[list[np.ndarray], float]:
    cap = cv2.VideoCapture(str(path))
    frames = []
    while True:
        ok, image = cap.read()
        if not ok:
            break
        frames.append(image)
    fps = float(cap.get(cv2.CAP_PROP_FPS))
    cap.release()
    return frames, fps


def _masks() -> tuple[np.ndarray, np.ndarray]:
    inside = np.zeros((HEIGHT, WIDTH), dtype=bool)
    inside[int(FACE.y1):int(FACE.y2), int(FACE.x1):int(FACE.x2)] = True
    near = np.zeros_like(inside)
    near[int(FACE.y1) - CODEC_MARGIN:int(FACE.y2) + CODEC_MARGIN, int(FACE.x1) - CODEC_MARGIN:int(FACE.x2) + CODEC_MARGIN] = True
    return inside, ~near


def _redactor() -> Redactor:
    return Redactor(FixedFaceDetector(), padding=0.0, hold_frames=0)


"""REDACTION-----------------------------------------------------------"""
def test_face_box_is_pixelated_and_the_rest_is_kept(source, tmp_path):
    dest = tmp_path / "redacted.webm"
    result = redacted_transcode(source, dest, _redactor(), None)
    src_frames, _ = _read_all(source)
    out_frames, _ = _read_all(dest)
    inside, outside = _masks()
    for original, redacted in zip(src_frames, out_frames):
        diff = np.abs(original.astype(np.int16) - redacted.astype(np.int16))
        assert diff[inside].mean() > 40  #The checkerboard is gone
        assert redacted[inside].var() < original[inside].var() * 0.5
        assert diff[outside].mean() < OUTSIDE_TOLERANCE
    assert result.faces_redacted == FRAMES
    assert result.codec == "VP80" and result.content_type == "video/webm"


def test_vehicle_boxes_from_the_general_detector_reach_the_redactor(source, tmp_path):
    detector = FakeDetector({0: [{"box": [10, 10, 60, 50], "class": "car", "group": "vehicle"}]})
    redactor = FakeRedactor()
    seen = []
    original = redactor.set_vehicle_boxes
    redactor.set_vehicle_boxes = lambda boxes: (seen.append(list(boxes)), original(boxes))  # type: ignore[method-assign]
    redacted_transcode(source, tmp_path / "out.webm", redactor, detector)
    assert seen[0] == [PixelBox(10, 10, 60, 50)]
    assert all(boxes == [] for boxes in seen[1:])
    assert len(seen) == FRAMES


"""FAIL CLOSED-----------------------------------------------------------"""
def test_redaction_failure_on_frame_3_leaves_no_output(source, tmp_path):
    out_dir = tmp_path / "out"
    out_dir.mkdir()
    dest = out_dir / "redacted.webm"
    redactor = FakeRedactor(fail_on=lambda number: number == 3)
    with pytest.raises(RuntimeError):
        redacted_transcode(source, dest, redactor, None)
    assert not dest.exists()
    assert list(out_dir.iterdir()) == []  #No temp file left behind


def test_unreadable_source_raises_and_leaves_no_output(tmp_path):
    bad = tmp_path / "bad.mp4"
    bad.write_bytes(b"not a video")
    out_dir = tmp_path / "out"
    out_dir.mkdir()
    with pytest.raises(TranscodeError):
        redacted_transcode(bad, out_dir / "redacted.webm", _redactor(), None)
    assert list(out_dir.iterdir()) == []


"""VERIFICATION-----------------------------------------------------------"""
def test_frame_count_and_duration_match_the_source(source, tmp_path):
    dest = tmp_path / "redacted.webm"
    result = redacted_transcode(source, dest, _redactor(), None)
    src_frames, src_fps = _read_all(source)
    out_frames, out_fps = _read_all(dest)
    assert len(out_frames) == len(src_frames) == FRAMES == result.frames_written
    assert abs(len(out_frames) / out_fps - len(src_frames) / src_fps) <= 1.0 / src_fps
    assert result.duration_seconds == pytest.approx(FRAMES / FPS, abs=1.0 / FPS)
    assert (result.width, result.height) == (WIDTH, HEIGHT)
