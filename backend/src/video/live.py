"""
#############################################################################
### Live video sources
###
### @file live.py
### @author Sebastian Russo
### @date 2026
#############################################################################

`LatestFrameReader` runs a thread that grabs frames from a stream and keeps only the latest
one, so a slow analysis drops frames instead of building a backlog. It reconnects with
exponential backoff and recreates the capture each time. `LiveSource` turns it into the
`VideoSource` the pipeline already uses: a sampler ticks at the sampling rate, skips missed
ticks, skips frames older than the age limit and stamps frames with monotonic seconds since the
run started. Raw frames stay in memory: one latest frame in the reader, one in the loop. The
clock, sleep and capture factory can be injected, and `FakeCapture` scripts gaps and
disconnects for tests. The stream URL is only used inside the reader thread and is never logged.
"""

#Native imports
import os
import threading
import time
from dataclasses import dataclass
from datetime import datetime, timezone
from typing import Callable, Iterator, Optional, Protocol

#Third-party imports
import numpy as np

from src.utils.custom_logger import log_handler
from src.video.source import Frame

#Request TCP for RTSP before the first capture is created (verify against your OpenCV build, spec gap G-9)
os.environ.setdefault("OPENCV_FFMPEG_CAPTURE_OPTIONS", "rtsp_transport;tcp")

BACKOFF_START = 1.0
BACKOFF_MAX = 30.0


class Capture(Protocol):
    """The part of cv2.VideoCapture the reader uses."""

    def isOpened(self) -> bool:  # pylint: disable=invalid-name
        """True when connected."""

    def grab(self) -> bool:
        """Advance to the next frame."""

    def retrieve(self) -> tuple[bool, Optional[np.ndarray]]:
        """Decode the grabbed frame."""

    def release(self) -> None:
        """Close."""


def open_cv_capture(url: str) -> Capture:
    """The real capture (FFmpeg backend)."""
    import cv2  # pylint: disable=import-outside-toplevel
    return cv2.VideoCapture(url, cv2.CAP_FFMPEG)


@dataclass(frozen=True)
class LatestFrame:
    """The newest decoded frame, its monotonic arrival time and wall-clock time."""

    image: np.ndarray
    monotonic: float
    captured_at: datetime


class LatestFrameReader(threading.Thread):
    """Keeps only the latest frame. ``url_provider`` is called for every connection attempt."""

    def __init__(self, url_provider: Callable[[], str], max_frame_age: float = 2.0, offline_after: float = 15.0,
                 min_interval: float = 0.05, capture_factory: Callable[[str], Capture] = open_cv_capture,
                 clock: Callable[[], float] = time.monotonic):
        super().__init__(daemon=True, name="live-reader")
        self._url_provider, self._factory, self._clock = url_provider, capture_factory, clock
        self._max_age, self._offline_after, self._min_interval = max_frame_age, offline_after, min_interval
        self._lock = threading.Lock()
        self._stop_event = threading.Event()
        self._latest: Optional[LatestFrame] = None
        self._created = clock()
        self._last_frame_at: Optional[float] = None
        self._connected = False
        self.frames_read = 0

    def stop(self) -> None:
        """Ask the thread to end."""
        self._stop_event.set()

    def run(self) -> None:
        backoff = BACKOFF_START
        while not self._stop_event.is_set():
            cap = None
            try:
                cap = self._factory(self._url_provider())
                if not cap.isOpened():
                    self._connected = False
                    self._stop_event.wait(backoff)
                    backoff = min(backoff * 2, BACKOFF_MAX)
                    continue
                backoff, self._connected = BACKOFF_START, True
                last_retrieve = 0.0
                while not self._stop_event.is_set():
                    if not cap.grab():  #Drains the camera buffer; a failed grab means reconnect
                        break
                    now = self._clock()
                    if now - last_retrieve >= self._min_interval:  #Decode only when needed
                        ok, image = cap.retrieve()
                        if ok and image is not None:
                            self.offer(image, now)
                            last_retrieve = now
            except Exception as exc:  # pylint: disable=broad-exception-caught
                log_handler.warning(f"Live reader error={type(exc).__name__}")  #Never the URL
                self._stop_event.wait(backoff)
                backoff = min(backoff * 2, BACKOFF_MAX)
            finally:
                self._connected = False
                if cap is not None:
                    cap.release()

    def offer(self, image: np.ndarray, now: Optional[float] = None) -> None:
        """Store a frame as the latest (also used by tests and the file loop)."""
        stamp = self._clock() if now is None else now
        with self._lock:
            self._latest = LatestFrame(image, stamp, datetime.now(timezone.utc))
            self._last_frame_at = stamp
            self.frames_read += 1

    def latest(self, max_age: Optional[float] = None) -> Optional[LatestFrame]:
        """The latest frame, or None when it is older than the age limit."""
        with self._lock:
            frame = self._latest
        limit = self._max_age if max_age is None else max_age
        if frame is None or self._clock() - frame.monotonic > limit:
            return None
        return frame

    def frame_age(self) -> Optional[float]:
        """Seconds since the last frame arrived."""
        with self._lock:
            last = self._last_frame_at
        return None if last is None else max(0.0, self._clock() - last)

    def health(self, degraded: bool = False) -> str:
        """connecting, online, degraded or offline."""
        age = self.frame_age()
        quiet = (self._clock() - self._created) if age is None else age
        if quiet > self._offline_after:
            return "offline"
        if age is None:
            return "connecting"
        if degraded or age > self._max_age:
            return "degraded"
        return "online"


class LiveSource:
    """VideoSource for a live run. The consumer pulls; the reader keeps only the latest frame."""

    frame_count = 0

    def __init__(self, reader: LatestFrameReader, width: int, height: int, should_stop: Callable[[], bool],
                 max_run_seconds: float, clock: Callable[[], float] = time.monotonic,
                 sleep: Callable[[float], None] = time.sleep, fps: float = 5.0,
                 on_idle: Optional[Callable[[], None]] = None):
        self._reader, self.width, self.height = reader, width, height
        self._should_stop, self._max_run, self._clock, self._sleep = should_stop, max_run_seconds, clock, sleep
        self.fps, self._on_idle = fps, on_idle
        self.dropped = 0  #Ticks that found no fresh frame, plus frames overwritten before they were used
        self.last_captured_at: Optional[datetime] = None  #Metadata only: never keep the raw image beyond its loop iteration
        self._last_used: Optional[float] = None

    @property
    def reader(self) -> LatestFrameReader:
        """The underlying reader (for health)."""
        return self._reader

    def frames(self, sampling_fps: float) -> Iterator[Frame]:
        interval = 1.0 / max(sampling_fps, 0.1)
        start = self._clock()
        next_tick = start
        number = 0
        while not self._should_stop() and self._clock() - start < self._max_run:
            now = self._clock()
            if now < next_tick:
                self._sleep(min(next_tick - now, 0.05))
                continue
            next_tick = max(next_tick + interval, now)  #Skip missed ticks; never build a backlog
            got = self._reader.latest()
            if got is None or got.monotonic == self._last_used:  #Stale or already processed
                self.dropped += 1
                if self._on_idle:
                    self._on_idle()
                continue
            self._last_used = got.monotonic
            self.last_captured_at = got.captured_at
            yield Frame(number, round(got.monotonic - start, 3), got.image)
            number += 1


class FakeCapture:
    """Scripted capture: a list of events, each ``"frame"``, ``"fail"`` (grab fails) or ``("gap", seconds)``."""

    def __init__(self, image: np.ndarray, events: list, clock_advance: Optional[Callable[[float], None]] = None,
                 opens: bool = True):
        self._image, self._events, self._advance, self._opens = image, list(events), clock_advance, opens

    def isOpened(self) -> bool:  # pylint: disable=invalid-name
        return self._opens

    def grab(self) -> bool:
        while self._events:
            event = self._events.pop(0)
            if event == "frame":
                return True
            if event == "fail":
                return False
            if isinstance(event, tuple) and self._advance:
                self._advance(event[1])
        return False

    def retrieve(self) -> tuple[bool, Optional[np.ndarray]]:
        return True, self._image.copy()

    def release(self) -> None:
        return None


class FileLoopCapture:
    """Development source: loops a local file at its own frame rate, as if it were a live stream."""

    def __init__(self, path: str):
        import cv2  # pylint: disable=import-outside-toplevel
        self._cap = cv2.VideoCapture(path)
        self._interval = 1.0 / max(self._cap.get(cv2.CAP_PROP_FPS) or 25.0, 1.0)
        self._cv2 = cv2

    def isOpened(self) -> bool:  # pylint: disable=invalid-name
        return self._cap.isOpened()

    def grab(self) -> bool:
        time.sleep(self._interval)
        if self._cap.grab():
            return True
        self._cap.set(self._cv2.CAP_PROP_POS_FRAMES, 0)  #Loop
        return self._cap.grab()

    def retrieve(self) -> tuple[bool, Optional[np.ndarray]]:
        return self._cap.retrieve()

    def release(self) -> None:
        self._cap.release()


def capture_for(kind: str) -> Callable[[str], Capture]:
    """The capture factory for a source kind."""
    return FileLoopCapture if kind == "file_loop" else open_cv_capture
