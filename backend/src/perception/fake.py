"""
#############################################################################
### Test doubles for detection and tracking
###
### @file fake.py
### @author Sebastian Russo
### @date 2026
#############################################################################

`FakeDetector` returns scripted detections per source frame number (any group).
`PassthroughTracker` keeps the track IDs from the script, so scenario tests are exact.
"""

#Native imports
from typing import Optional

#Third-party imports
import numpy as np

from src.models.enums import ObjectGroup
from src.perception.types import Detection
from src.redaction.types import PixelBox

#Script entry: {"track_id": 17, "box": [x1, y1, x2, y2], "confidence": 0.94, "group": "person", "class": "person"}


class FakeDetector:
    """Scripted detector. ``script`` maps frame numbers (int or str) to a list of entries."""

    def __init__(self, script: dict, name: str = "general", groups: Optional[list[ObjectGroup]] = None,
                 every_n_frames: int = 1):
        self._script = {int(k): v for k, v in script.get("frames", script).items()}
        self.name = name
        self.model = "fake"
        self.groups = groups or [ObjectGroup.PERSON]
        self.every_n_frames = every_n_frames
        self.available = True
        self.reason: Optional[str] = None

    def detect(self, image_bgr: np.ndarray, frame_number: int, min_confidence: float,
               person_boxes: Optional[list[PixelBox]] = None) -> list[Detection]:
        out = []
        for entry in self._script.get(frame_number, []):
            conf = float(entry.get("confidence", 0.9))
            if conf < min_confidence:
                continue
            x1, y1, x2, y2 = entry["box"]
            out.append(Detection(
                box=PixelBox(x1, y1, x2, y2), confidence=conf, class_name=entry.get("class", "person"),
                object_group=ObjectGroup(entry.get("group", "person")), source_detector=self.name,
                track_id=entry.get("track_id"),
            ))
        return out


class PassthroughTracker:
    """Keeps the scripted track IDs. Detections without an ID are dropped (not tracks)."""

    def update(self, detections: list[Detection], frame_number: int) -> list[Detection]:
        return [d for d in detections if d.track_id is not None]
