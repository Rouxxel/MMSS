"""
#############################################################################
### Face detection for redaction
###
### @file faces.py
### @author Sebastian Russo
### @date 2026
#############################################################################

YuNet through OpenCV's FaceDetectorYN. Used only to find regions to pixelate.
Landmarks are discarded immediately; nothing about a face is stored or logged.
"""

#Native imports
from pathlib import Path
from typing import Protocol

#Third-party imports
import cv2
import numpy as np

from src.redaction.types import PixelBox

INFERENCE_WIDTH = 640
MIN_FACE_PIXELS = 8  #Smaller detections are ignored (below this a face is unrecognizable anyway)


class FaceDetector(Protocol):
    """Finds face rectangles in a BGR image, in the image's own pixel coordinates."""

    def detect(self, image: np.ndarray) -> list[PixelBox]:
        """Return face boxes."""


class YuNetFaceDetector:
    """OpenCV YuNet face detector. A low score threshold favors recall over precision."""

    def __init__(self, model_path: str, score_threshold: float = 0.5, inference_width: int = INFERENCE_WIDTH):
        if not Path(model_path).is_file():
            raise FileNotFoundError("face model file not found")
        self._model_path = model_path
        self._score = score_threshold
        self._width = inference_width
        self._detector = cv2.FaceDetectorYN.create(
            model_path, "", (320, 320), score_threshold=score_threshold, nms_threshold=0.3, top_k=5000
        )

    def detect(self, image: np.ndarray) -> list[PixelBox]:
        """Detect faces on a downscaled copy and scale the boxes back up."""
        height, width = image.shape[:2]
        scale = min(1.0, self._width / float(width))
        small = image if scale == 1.0 else cv2.resize(
            image, (max(1, round(width * scale)), max(1, round(height * scale))), interpolation=cv2.INTER_AREA
        )
        self._detector.setInputSize((small.shape[1], small.shape[0]))
        _, faces = self._detector.detect(small)
        if faces is None:
            return []
        boxes: list[PixelBox] = []
        for row in faces:  #Columns 0..3 are x, y, w, h. The rest (landmarks, score) are ignored.
            x, y, w, h = (float(v) / scale for v in row[:4])
            if w < MIN_FACE_PIXELS or h < MIN_FACE_PIXELS:
                continue
            boxes.append(PixelBox(x, y, x + w, y + h))
        return boxes
