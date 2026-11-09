"""
#############################################################################
### RF-DETR adapter (general detector)
###
### @file rfdetr_adapter.py
### @author Sebastian Russo
### @date 2026
#############################################################################

Wraps an Apache-2.0 RF-DETR checkpoint trained on COCO. Keeps only the classes in the
registry (people, animals, vehicles, plus knife and baseball bat as low-trust
candidates), downscales before inference and scales boxes back to source pixels.
Without weights the adapter is unavailable and never raises. The model loads lazily
once per process. Input to the model is RGB.
"""

#Native imports
from pathlib import Path
from typing import Optional

#Third-party imports
import cv2
import numpy as np

from src.models.enums import ObjectGroup
from src.models.registry import is_valid_class
from src.perception.types import Detection
from src.redaction.types import PixelBox
from src.utils.custom_logger import log_handler

#COCO name -> (group, registry class)
COCO_TO_REGISTRY: dict[str, tuple[ObjectGroup, str]] = {
    "person": (ObjectGroup.PERSON, "person"),
    "knife": (ObjectGroup.BLADED_CANDIDATE, "knife"),
    "baseball bat": (ObjectGroup.BLUNT_CANDIDATE, "bat"),
    **{n: (ObjectGroup.ANIMAL, n) for n in
       ("bird", "cat", "dog", "horse", "sheep", "cow", "elephant", "bear", "zebra", "giraffe")},
    **{n: (ObjectGroup.VEHICLE, n) for n in ("car", "truck", "bus", "motorcycle", "bicycle")},
}

MODEL_CLASSES = {"rfdetr-nano": "RFDETRNano", "rfdetr-small": "RFDETRSmall", "rfdetr-medium": "RFDETRMedium"}


class RFDetrCocoAdapter:
    """RF-DETR trained on COCO, restricted to the class registry."""

    def __init__(self, name: str, model: str, weights_path: Path, groups: list[ObjectGroup],
                 every_n_frames: int = 1, inference_max_width: int = 960):
        self.name = name
        self.model = model
        self.groups = groups
        self.every_n_frames = every_n_frames
        self._weights = weights_path
        self._max_width = inference_max_width
        self._model = None
        self._id_to_name: dict[int, str] = {}
        self.available = model in MODEL_CLASSES and weights_path.is_file()
        self.reason: Optional[str] = None
        if model not in MODEL_CLASSES:
            self.reason = f"unknown model '{model}'"
        elif not weights_path.is_file():
            self.reason = "weights file not found"

    def _load(self) -> None:
        import rfdetr  # pylint: disable=import-outside-toplevel
        from rfdetr.assets.coco_classes import COCO_CLASSES  # pylint: disable=import-outside-toplevel
        cls = getattr(rfdetr, MODEL_CLASSES[self.model])
        self._model = cls(pretrain_weights=str(self._weights))
        self._id_to_name = dict(COCO_CLASSES)
        log_handler.info(f"Detector loaded name={self.name} model={self.model}")

    def detect(self, image_bgr: np.ndarray, frame_number: int, min_confidence: float,
               person_boxes: Optional[list[PixelBox]] = None) -> list[Detection]:
        if not self.available:
            return []
        if self._model is None:
            self._load()
        height, width = image_bgr.shape[:2]
        scale = min(1.0, self._max_width / float(width))
        small = image_bgr if scale == 1.0 else cv2.resize(
            image_bgr, (max(1, round(width * scale)), max(1, round(height * scale))), interpolation=cv2.INTER_AREA
        )
        rgb = cv2.cvtColor(small, cv2.COLOR_BGR2RGB)
        result = self._model.predict(rgb, threshold=min_confidence)  #supervision.Detections
        detections: list[Detection] = []
        for xyxy, conf, class_id in zip(result.xyxy, result.confidence, result.class_id):
            mapped = COCO_TO_REGISTRY.get(self._id_to_name.get(int(class_id), ""))
            if mapped is None or mapped[0] not in self.groups or not is_valid_class(*mapped):
                continue
            x1, y1, x2, y2 = (float(v) / scale for v in xyxy)
            x1, x2 = max(0.0, min(x1, width)), max(0.0, min(x2, width))
            y1, y2 = max(0.0, min(y1, height)), max(0.0, min(y2, height))
            if x2 - x1 < 1.0 or y2 - y1 < 1.0:
                continue
            detections.append(Detection(
                box=PixelBox(x1, y1, x2, y2), confidence=round(float(conf), 4), class_name=mapped[1],
                object_group=mapped[0], source_detector=self.name,
            ))
        return detections
