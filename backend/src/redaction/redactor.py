"""
#############################################################################
### Redactor
###
### @file redactor.py
### @author Sebastian Russo
### @date 2026
#############################################################################

The only place that creates `RedactedFrame`. `apply()` copies the raw image,
pixelates faces and plates at full source resolution and returns the redacted
frame with counts only. There is no setting that turns redaction off, and no code
path returns the raw frame. `FakeRedactor` takes scripted boxes but uses the real
pixelation, so tests exercise the same pixel code.

Vehicle boxes for the plate fallback are set per frame by the pipeline
(`set_vehicle_boxes`), taken from the general detector. They belong to one frame only.
"""

#Native imports
from typing import Callable, Optional

#Third-party imports
import numpy as np

from src.redaction.faces import FaceDetector
from src.redaction.hold import HoldBuffer
from src.redaction.pixelate import pixelate_boxes
from src.redaction.plates import lower_bands
from src.redaction.types import _TOKEN, PixelBox, RedactedFrame, RedactionResult
from src.video.source import Frame


class Redactor:
    """Face and plate redaction with hold frames."""

    def __init__(self, faces: FaceDetector, padding: float = 0.25, hold_frames: int = 3,
                 plate_mode: str = "fallback"):
        self._faces = faces
        self._vehicle_boxes: list[PixelBox] = []
        self._padding = padding
        self._hold = HoldBuffer(hold_frames)
        self.plate_mode = plate_mode

    def reset(self) -> None:
        """Start of a new run: forget held boxes."""
        self._hold.clear()
        self._vehicle_boxes = []

    def set_vehicle_boxes(self, boxes: list[PixelBox]) -> None:
        """Vehicle boxes of the next frame (from the general detector), used for the plate fallback."""
        self._vehicle_boxes = list(boxes)

    def apply(self, raw: Frame) -> RedactionResult:
        """Return the redacted version of ``raw``. Raises on any failure (the caller drops the frame)."""
        image = raw.image.copy()  #Never blur in the caller's buffer
        faces = self._faces.detect(image)
        plates = lower_bands(self._vehicle_boxes)
        self._vehicle_boxes = []  #Boxes belong to one frame only
        boxes = self._hold.merge(faces + plates)
        pixelate_boxes(image, boxes, self._padding)
        frame = RedactedFrame(image, raw.frame_number, raw.timestamp_seconds, _token=_TOKEN)
        return RedactionResult(frame=frame, faces=len(faces), plates=len(plates))


class FakeRedactor:
    """Test redactor: boxes come from a script, pixelation is the real code."""

    def __init__(
        self, script: Callable[[int], tuple[list[PixelBox], list[PixelBox]]] | None = None,
        padding: float = 0.0, hold_frames: int = 0, fail_on: Optional[Callable[[int], bool]] = None,
    ):
        self._script = script or (lambda _n: ([], []))
        self._padding = padding
        self._hold = HoldBuffer(hold_frames)
        self._fail_on = fail_on
        self.plate_mode = "fallback"
        self.last_vehicle_boxes: list[PixelBox] = []

    def reset(self) -> None:
        """Start of a new run."""
        self._hold.clear()

    def set_vehicle_boxes(self, boxes: list[PixelBox]) -> None:
        """Interface parity with Redactor; recorded so tests can inspect it."""
        self.last_vehicle_boxes = list(boxes)

    def apply(self, raw: Frame) -> RedactionResult:
        """Same contract as Redactor.apply."""
        if self._fail_on is not None and self._fail_on(raw.frame_number):
            raise RuntimeError("scripted redaction failure")
        faces, plates = self._script(raw.frame_number)
        image: np.ndarray = raw.image.copy()
        pixelate_boxes(image, self._hold.merge(faces + plates), self._padding)
        frame = RedactedFrame(image, raw.frame_number, raw.timestamp_seconds, _token=_TOKEN)
        return RedactionResult(frame=frame, faces=len(faces), plates=len(plates))


def load_stored_frame(image: np.ndarray, frame_number: int, timestamp_seconds: float) -> RedactedFrame:
    """
    Re-wrap an image read back from the frame store.

    The frame store only ever contains images written from a RedactedFrame, so this
    does not weaken the guarantee. Never call it with anything that did not come from
    `frame_store.read_frame`.
    """
    return RedactedFrame(image, frame_number, timestamp_seconds, _token=_TOKEN)
