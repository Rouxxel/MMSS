"""
#############################################################################
### Video sources and sampling
###
### @file source.py
### @author Sebastian Russo
### @date 2026
#############################################################################

`VideoSource` yields sampled frames with timestamps. Everything downstream works
on `Frame` values and never touches `cv2.VideoCapture`. `FileVideoSource` reads a
file sequentially (grab for skipped frames, retrieve for sampled ones).
`SyntheticVideoSource` produces scripted frames for tests.
"""

#Native imports
import math
from dataclasses import dataclass
from pathlib import Path
from typing import Callable, Iterator, Optional, Protocol

#Third-party imports
import cv2
import numpy as np


@dataclass(frozen=True)
class Frame:
    """A raw decoded frame. Raw frames live in memory for one loop iteration only."""

    frame_number: int
    timestamp_seconds: float
    image: np.ndarray


class VideoSource(Protocol):
    """A source of sampled frames."""

    fps: float
    width: int
    height: int
    frame_count: int

    def frames(self, sampling_fps: float) -> Iterator[Frame]:
        """Yield sampled frames in order."""


def sampling_step(source_fps: float, sampling_fps: float) -> int:
    """Every Nth source frame is sampled. At least 1. ``sampling_fps`` is clamped to [0.5, source_fps]."""
    clamped = min(max(sampling_fps, 0.5), source_fps)
    return max(1, round(source_fps / clamped))


def expected_sampled_frames(frame_count: int, step: int) -> int:
    """Number of sampled frames for ``frame_count`` source frames. Frame 0 is always sampled."""
    return math.ceil(frame_count / step) if frame_count > 0 else 0


class FileVideoSource:
    """Reads an MP4 file with OpenCV."""

    def __init__(self, path: Path, fps: float, width: int, height: int, frame_count: int,
                 timestamp_source: str = "computed"):
        self._path = path
        self.fps = fps
        self.width = width
        self.height = height
        self.frame_count = frame_count
        self._use_container_time = timestamp_source == "container"

    def frames(self, sampling_fps: float) -> Iterator[Frame]:
        step = sampling_step(self.fps, sampling_fps)
        cap = cv2.VideoCapture(str(self._path))
        try:
            number = 0
            while cap.grab():  #Stop on the first failed grab; the reported frame count can be an estimate
                if number % step == 0:
                    if self._use_container_time:
                        seconds = float(cap.get(cv2.CAP_PROP_POS_MSEC)) / 1000.0
                    else:
                        seconds = number / self.fps
                    ok, image = cap.retrieve()
                    if ok:
                        yield Frame(number, round(max(seconds, 0.0), 3), image)
                    else:
                        yield Frame(number, round(seconds, 3), None)  # type: ignore[arg-type]
                number += 1
        finally:
            cap.release()


class SyntheticVideoSource:
    """Scripted frames with correct timestamps, for tests."""

    def __init__(self, fps: float = 10.0, width: int = 64, height: int = 48, frame_count: int = 30,
                 painter: Optional[Callable[[int, np.ndarray], None]] = None):
        self.fps = fps
        self.width = width
        self.height = height
        self.frame_count = frame_count
        self._painter = painter

    def frames(self, sampling_fps: float) -> Iterator[Frame]:
        step = sampling_step(self.fps, sampling_fps)
        for number in range(0, self.frame_count, step):
            image = np.zeros((self.height, self.width, 3), dtype=np.uint8)
            if self._painter:
                self._painter(number, image)
            yield Frame(number, round(number / self.fps, 3), image)
