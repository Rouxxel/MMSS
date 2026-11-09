"""
#############################################################################
### Specialist adapters (weapons, hazards, signs)
###
### @file specialist_adapter.py
### @author Sebastian Russo
### @date 2026
#############################################################################

One adapter class for the fine-tuned RF-DETR checkpoints (`weapons`, `hazards`, `signs`). Each
checkpoint comes with a class list (JSON, in model order) and a mapping from class name to
object group, taken from `config/detector_bank.json`. A class that is not in the registry for
its group is dropped. Without weights or a class list the adapter is unavailable and never
raises: the UI shows "No weights installed".

These adapters run on the redacted frame only. The weapons adapter can run person-gated: it
crops each person box (padded), upscales the crop to the inference width, detects and maps
the boxes back. This helps with small objects and is cheaper than a full-frame pass when few
people are present. It falls back to the full frame when there are none or many.

The loading call for a fine-tuned checkpoint must be confirmed with the first trained model
(task B5.12); tests inject a fake loader.
"""

#Native imports
import json
from pathlib import Path
from typing import Any, Callable, Optional

#Third-party imports
import cv2
import numpy as np

from src.models.enums import ObjectGroup
from src.models.registry import FORBIDDEN_CLASS_NAMES, is_valid_class
from src.perception.types import Detection
from src.redaction.types import PixelBox
from src.utils.custom_logger import log_handler

CROP_PADDING = 0.25
MAX_GATED_PEOPLE = 8  #With more people than this a full-frame pass is cheaper
MIN_CROP_PIXELS = 24


class Predictor:
    """What the adapter needs from a loaded model: an RGB image in, (xyxy, confidence, class_id) rows out."""

    def predict(self, rgb: np.ndarray, threshold: float) -> list[tuple[tuple[float, float, float, float], float, int]]:
        """Return detections."""
        raise NotImplementedError


class RFDetrPredictor(Predictor):
    """Fine-tuned RF-DETR checkpoint."""

    def __init__(self, model: str, weights: Path):
        import rfdetr  # pylint: disable=import-outside-toplevel
        names = {"rfdetr-nano": "RFDETRNano", "rfdetr-small": "RFDETRSmall", "rfdetr-medium": "RFDETRMedium"}
        self._model = getattr(rfdetr, names[model])(pretrain_weights=str(weights))

    def predict(self, rgb: np.ndarray, threshold: float):
        result = self._model.predict(rgb, threshold=threshold)
        return [(tuple(float(v) for v in xyxy), float(conf), int(cid))
                for xyxy, conf, cid in zip(result.xyxy, result.confidence, result.class_id)]


class SpecialistAdapter:
    """A fine-tuned detector for one or more specialist object groups."""

    def __init__(self, name: str, model: str, weights_path: Path, classes_path: Path,
                 class_to_group: dict[str, str], every_n_frames: int = 1, inference_max_width: int = 640,
                 person_gated: bool = False, loader: Optional[Callable[[], Predictor]] = None):
        self.name = name
        self.model = model
        self.every_n_frames = every_n_frames
        self.groups = sorted({ObjectGroup(g) for g in class_to_group.values()}, key=lambda g: g.value)
        self._class_to_group = class_to_group
        self._weights = weights_path
        self._classes_path = classes_path
        self._max_width = inference_max_width
        self._person_gated = person_gated
        self._loader = loader or (lambda: RFDetrPredictor(model, weights_path))
        self._predictor: Optional[Predictor] = None
        self._classes: list[str] = []
        self.reason: Optional[str] = None
        self.available = True
        if not weights_path.is_file():
            self.available, self.reason = False, "weights not installed"
        elif not classes_path.is_file():
            self.available, self.reason = False, "class list not found"
        else:
            self._classes = json.loads(classes_path.read_text(encoding="utf-8"))
            bad = [c for c in class_to_group if c in FORBIDDEN_CLASS_NAMES or
                   not is_valid_class(ObjectGroup(class_to_group[c]), c)]
            if bad:
                self.available, self.reason = False, f"classes not in the registry: {', '.join(bad)}"

    def _ensure(self) -> Predictor:
        if self._predictor is None:
            self._predictor = self._loader()
            log_handler.info(f"Detector loaded name={self.name} model={self.model}")
        return self._predictor

    def _convert(self, rows, dx: float, dy: float, scale: float, width: int, height: int) -> list[Detection]:
        out = []
        for (x1, y1, x2, y2), conf, class_id in rows:
            name = self._classes[class_id] if 0 <= class_id < len(self._classes) else ""
            group = self._class_to_group.get(name)
            if group is None:
                continue
            box = PixelBox(
                max(0.0, min(x1 / scale + dx, width)), max(0.0, min(y1 / scale + dy, height)),
                max(0.0, min(x2 / scale + dx, width)), max(0.0, min(y2 / scale + dy, height)),
            )
            if box.x2 - box.x1 < 1.0 or box.y2 - box.y1 < 1.0:
                continue
            out.append(Detection(box=box, confidence=round(conf, 4), class_name=name,
                                 object_group=ObjectGroup(group), source_detector=self.name))
        return out

    def _run(self, image: np.ndarray, threshold: float) -> tuple[list, float]:
        height, width = image.shape[:2]
        scale = min(1.0, self._max_width / float(width))
        small = image if scale == 1.0 else cv2.resize(
            image, (max(1, round(width * scale)), max(1, round(height * scale))), interpolation=cv2.INTER_AREA)
        return self._ensure().predict(cv2.cvtColor(small, cv2.COLOR_BGR2RGB), threshold), scale

    def detect(self, image_bgr: np.ndarray, frame_number: int, min_confidence: float,
               person_boxes: Optional[list[PixelBox]] = None) -> list[Detection]:
        if not self.available:
            return []
        height, width = image_bgr.shape[:2]
        if self._person_gated and person_boxes and len(person_boxes) <= MAX_GATED_PEOPLE:
            detections: list[Detection] = []
            for person in person_boxes:
                pad_x, pad_y = (person.x2 - person.x1) * CROP_PADDING, (person.y2 - person.y1) * CROP_PADDING
                x1, y1 = max(0, int(person.x1 - pad_x)), max(0, int(person.y1 - pad_y))
                x2, y2 = min(width, int(person.x2 + pad_x)), min(height, int(person.y2 + pad_y))
                if x2 - x1 < MIN_CROP_PIXELS or y2 - y1 < MIN_CROP_PIXELS:
                    continue
                rows, scale = self._run(image_bgr[y1:y2, x1:x2], min_confidence)
                detections += self._convert(rows, x1, y1, scale, width, height)
            return detections
        rows, scale = self._run(image_bgr, min_confidence)
        return self._convert(rows, 0, 0, scale, width, height)


def describe(adapter: Any) -> dict[str, Any]:
    """Small dict for logs and the API."""
    return {"name": adapter.name, "available": adapter.available, "reason": adapter.reason}
