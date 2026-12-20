"""
#############################################################################
### Redacted transcode
###
### @file transcode.py
### @author Sebastian Russo
### @date 2026
#############################################################################

Writes a redacted, browser-playable copy of an uploaded video. Every source frame
(not only the sampled ones) goes through the same redaction as the analysis
pipeline: vehicle boxes from the general detector feed the plate fallback, then
`redactor.apply()` pixelates faces and plates. Only redacted pixels are written.

The output is WebM/VP8 (`VP80`): the pip OpenCV wheel has no software H.264
encoder, and VP8 plays in every current browser. The file is written to a temp
file next to `dest`, verified (readable, same frame count, duration within one
frame) and only then renamed to `dest`. Any failure deletes the partial output
and raises (fail closed).
"""

#Native imports
import os
import tempfile
from dataclasses import dataclass
from pathlib import Path
from typing import Optional

#Third-party imports
import cv2

from src.models.enums import ObjectGroup
from src.perception.types import Detector
from src.utils.custom_logger import log_handler
from src.video.source import Frame

CODEC = "VP80"
CONTAINER_SUFFIX = ".webm"
CONTENT_TYPE = "video/webm"
VEHICLE_MIN_CONFIDENCE = 0.25  #Low on purpose: a missed vehicle means a missed plate


class TranscodeError(Exception):
    """The redacted transcode failed; no output file was left behind."""


@dataclass(frozen=True)
class TranscodeResult:
    """Facts about a finished redacted transcode."""

    frames_written: int
    duration_seconds: float
    fps: float
    width: int
    height: int
    codec: str
    content_type: str
    faces_redacted: int
    plates_redacted: int


@dataclass
class _Counts:
    frames: int = 0
    faces: int = 0
    plates: int = 0


def _vehicle_boxes(detector: Optional[Detector], frame: Frame) -> list:
    """Vehicle boxes of one raw frame from the general detector (boxes only, as in run_analysis)."""
    if detector is None or not getattr(detector, "available", True):
        return []
    detections = detector.detect(frame.image, frame.frame_number, VEHICLE_MIN_CONFIDENCE)
    return [d.box for d in detections if d.object_group == ObjectGroup.VEHICLE]


def _open_source(src: Path) -> tuple[cv2.VideoCapture, float, int, int]:
    cap = cv2.VideoCapture(str(src))
    fps = float(cap.get(cv2.CAP_PROP_FPS))
    width = int(cap.get(cv2.CAP_PROP_FRAME_WIDTH))
    height = int(cap.get(cv2.CAP_PROP_FRAME_HEIGHT))
    if not cap.isOpened() or fps <= 0 or width <= 0 or height <= 0:
        cap.release()
        raise TranscodeError(f"could not open source video {src.name}")
    return cap, fps, width, height


def _redact_all(cap: cv2.VideoCapture, writer: cv2.VideoWriter, redactor, detector: Optional[Detector],
                fps: float) -> _Counts:
    """Redact and write every frame. Raises on the first frame that cannot be redacted."""
    counts = _Counts()
    while True:
        ok, image = cap.read()
        if not ok:
            break
        raw = Frame(counts.frames, round(counts.frames / fps, 3), image)
        redactor.set_vehicle_boxes(_vehicle_boxes(detector, raw))
        result = redactor.apply(raw)  #Raises on failure: the whole transcode is aborted
        writer.write(result.frame.image)
        counts.frames += 1
        counts.faces += result.faces
        counts.plates += result.plates
    return counts


def _count_frames(path: Path) -> tuple[int, float]:
    """Frame count (by reading, metadata can be an estimate) and fps of a written file."""
    cap = cv2.VideoCapture(str(path))
    try:
        if not cap.isOpened():
            raise TranscodeError("the redacted output is not readable")
        fps = float(cap.get(cv2.CAP_PROP_FPS))
        count = 0
        while cap.grab():
            count += 1
        return count, fps
    finally:
        cap.release()


def _verify(path: Path, expected_frames: int, fps: float) -> None:
    """Readable, same frame count, duration within one frame. Raises TranscodeError otherwise."""
    count, out_fps = _count_frames(path)
    if expected_frames == 0 or count != expected_frames:
        raise TranscodeError(f"redacted output has {count} frames, source has {expected_frames}")
    if out_fps <= 0 or abs(count / out_fps - expected_frames / fps) > 1.0 / fps:
        raise TranscodeError("redacted output duration does not match the source")


def _write_temp(src: Path, temp: Path, redactor, detector: Optional[Detector]) -> TranscodeResult:
    cap, fps, width, height = _open_source(src)
    writer = cv2.VideoWriter(str(temp), cv2.VideoWriter_fourcc(*CODEC), fps, (width, height))
    try:
        if not writer.isOpened():
            raise TranscodeError(f"OpenCV could not open a {CODEC} writer")
        counts = _redact_all(cap, writer, redactor, detector, fps)
    finally:
        writer.release()
        cap.release()
    _verify(temp, counts.frames, fps)
    return TranscodeResult(
        frames_written=counts.frames, duration_seconds=round(counts.frames / fps, 3), fps=fps,
        width=width, height=height, codec=CODEC, content_type=CONTENT_TYPE,
        faces_redacted=counts.faces, plates_redacted=counts.plates,
    )


def redacted_transcode(src: Path, dest: Path, redactor, general_detector: Optional[Detector] = None) -> TranscodeResult:
    """
    Write a redacted WebM/VP8 copy of ``src`` to ``dest``.

    Every frame is redacted with ``redactor`` (vehicle boxes from ``general_detector``
    feed the plate fallback). Fail closed: on any error the partial output is deleted,
    ``dest`` is not created, and the error is raised.
    """
    redactor.reset()
    fd, name = tempfile.mkstemp(suffix=CONTAINER_SUFFIX, prefix=".transcode-", dir=dest.parent)
    os.close(fd)
    temp = Path(name)
    try:
        result = _write_temp(src, temp, redactor, general_detector)
        os.replace(temp, dest)
    except BaseException:
        temp.unlink(missing_ok=True)
        log_handler.error(f"Redacted transcode of {src.name} failed; partial output deleted")
        raise
    log_handler.info(f"Redacted transcode of {src.name}: {result.frames_written} frames, codec {result.codec}")
    return result
