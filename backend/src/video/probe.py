"""
#############################################################################
### Video probe
###
### @file probe.py
### @author Sebastian Russo
### @date 2026
#############################################################################

Opens a video with OpenCV, checks that it decodes, reads its metadata and decides
which timestamp source to use (container timestamps or frame_number / fps).
The probe never returns frames; it only reads metadata.
"""

#Native imports
from dataclasses import dataclass
from pathlib import Path

#Third-party imports
import cv2

PROBE_FRAMES = 100
STEP_TOLERANCE = 0.25  #Container steps must be within 25% of 1/fps


class ProbeError(Exception):
    """The file could not be decoded or its metadata is implausible."""


@dataclass(frozen=True)
class ProbeResult:
    """Metadata of a decodable video."""

    fps: float
    frame_count: int
    width: int
    height: int
    duration_seconds: float
    codec: str
    timestamp_source: str  #"container" or "computed"


def _fourcc(value: float) -> str:
    code = int(value)
    chars = "".join(chr((code >> (8 * i)) & 0xFF) for i in range(4))
    cleaned = chars.strip("\x00 ")
    return cleaned if cleaned.isprintable() and cleaned else "unknown"


def detect_timestamp_source(timestamps: list[float], fps: float) -> str:
    """'container' when timestamps are strictly increasing with steps close to 1/fps."""
    if len(timestamps) < 2 or fps <= 0:
        return "computed"
    expected = 1.0 / fps
    for previous, current in zip(timestamps, timestamps[1:]):
        step = current - previous
        if step <= 0 or abs(step - expected) > STEP_TOLERANCE * expected:
            return "computed"
    return "container"


def probe_video(path: Path) -> ProbeResult:
    """Probe a video file. Raises ProbeError when it does not decode."""
    cap = cv2.VideoCapture(str(path))
    try:
        if not cap.isOpened():
            raise ProbeError("OpenCV could not open the file.")
        fps = float(cap.get(cv2.CAP_PROP_FPS))
        frame_count = int(cap.get(cv2.CAP_PROP_FRAME_COUNT))
        width = int(cap.get(cv2.CAP_PROP_FRAME_WIDTH))
        height = int(cap.get(cv2.CAP_PROP_FRAME_HEIGHT))
        codec = _fourcc(cap.get(cv2.CAP_PROP_FOURCC))
        ok, _ = cap.read()
        if not ok:
            raise ProbeError("OpenCV could not read the first frame.")
        if fps <= 0 or frame_count <= 0 or width <= 0 or height <= 0:
            raise ProbeError("The video reports missing or implausible metadata.")
        timestamps = [float(cap.get(cv2.CAP_PROP_POS_MSEC)) / 1000.0]
        while len(timestamps) < PROBE_FRAMES:
            ok, _ = cap.read()
            if not ok:
                break
            timestamps.append(float(cap.get(cv2.CAP_PROP_POS_MSEC)) / 1000.0)
        return ProbeResult(
            fps=fps, frame_count=frame_count, width=width, height=height,
            duration_seconds=round(frame_count / fps, 3), codec=codec,
            timestamp_source=detect_timestamp_source(timestamps, fps),
        )
    finally:
        cap.release()
