"""
#############################################################################
### Detector bank
###
### @file bank.py
### @author Sebastian Russo
### @date 2026
#############################################################################

A list of detector adapters with schedules. `general` is the only adapter that sees
the raw frame (in memory, boxes only); all others run on the redacted frame. Results
of different adapters are merged with class-wise NMS so two adapters finding the same
object give one detection. An adapter that is skipped on a frame contributes nothing
(no ghost detections).
"""

#Native imports
import json
from pathlib import Path
from typing import Optional

#Third-party imports
import numpy as np

from src.core_specs.configuration.settings import get_settings
from src.models.enums import ObjectGroup
from src.perception.rfdetr_adapter import RFDetrCocoAdapter
from src.perception.specialist_adapter import SpecialistAdapter
from src.perception.types import Detection, Detector
from src.redaction.types import PixelBox

RAW_DETECTOR = "general"
NMS_IOU = 0.5


def iou(a: PixelBox, b: PixelBox) -> float:
    """Intersection over union of two boxes."""
    ix = max(0.0, min(a.x2, b.x2) - max(a.x1, b.x1))
    iy = max(0.0, min(a.y2, b.y2) - max(a.y1, b.y1))
    inter = ix * iy
    union = (a.x2 - a.x1) * (a.y2 - a.y1) + (b.x2 - b.x1) * (b.y2 - b.y1) - inter
    return inter / union if union > 0 else 0.0


def class_wise_nms(detections: list[Detection], threshold: float = NMS_IOU) -> list[Detection]:
    """Keep the highest-confidence detection among overlapping ones of the same class."""
    kept: list[Detection] = []
    for det in sorted(detections, key=lambda d: (-d.confidence, d.box.x1, d.box.y1)):
        if all(not (k.class_name == det.class_name and iou(k.box, det.box) > threshold) for k in kept):
            kept.append(det)
    return kept


class DetectorBank:
    """Adapters plus schedules."""

    def __init__(self, adapters: list[Detector]):
        self.adapters = adapters

    def groups_run(self, sample_index: int) -> set[str]:
        """Object groups whose detector runs on this sample (used so scheduled groups are counted fairly)."""
        return {g.value for a in self.adapters if a.available and sample_index % a.every_n_frames == 0
                for g in a.groups}

    def _run(self, adapters: list[Detector], image: np.ndarray, sample_index: int, frame_number: int,
             min_confidence: float, person_boxes: Optional[list[PixelBox]] = None) -> list[Detection]:
        out: list[Detection] = []
        for adapter in adapters:
            if adapter.available and sample_index % adapter.every_n_frames == 0:
                out.extend(adapter.detect(image, frame_number, min_confidence, person_boxes=person_boxes))
        return out

    def detect_raw(self, raw_image: np.ndarray, sample_index: int, frame_number: int,
                   min_confidence: float) -> list[Detection]:
        """Run the adapters allowed to read the raw frame (boxes only)."""
        return self._run([a for a in self.adapters if a.name == RAW_DETECTOR], raw_image, sample_index,
                         frame_number, min_confidence)

    def detect_redacted(self, redacted_image: np.ndarray, sample_index: int, frame_number: int,
                        min_confidence: float, person_boxes: Optional[list[PixelBox]] = None) -> list[Detection]:
        """Run all other adapters on the redacted frame."""
        return self._run([a for a in self.adapters if a.name != RAW_DETECTOR], redacted_image, sample_index,
                         frame_number, min_confidence, person_boxes)

    @staticmethod
    def merge(detections: list[Detection], default_threshold: float,
              group_thresholds: Optional[dict[str, float]] = None) -> list[Detection]:
        """Apply per-group confidence thresholds, then class-wise NMS."""
        overrides = group_thresholds or {}
        kept = [d for d in detections if d.confidence >= overrides.get(d.object_group.value, default_threshold)]
        return class_wise_nms(kept)


"""CONFIG-----------------------------------------------------------"""
def load_bank_config(path: Optional[str] = None) -> list[dict]:
    """The `detectors` list from config/detector_bank.json."""
    file = Path(path or get_settings().detector_bank)
    if not file.is_file():
        return []
    return json.loads(file.read_text(encoding="utf-8")).get("detectors", [])


def build_bank(only: Optional[list[str]] = None) -> DetectorBank:
    """Build adapters from the config. Adapters without weights are created unavailable."""
    settings = get_settings()
    adapters: list[Detector] = []
    for entry in load_bank_config():
        if only is not None and entry["name"] not in only:
            continue
        groups = [ObjectGroup(g) for g in entry["groups"]]
        if entry.get("adapter") == "rfdetr_finetuned":
            adapters.append(SpecialistAdapter(
                name=entry["name"], model=entry["model"], weights_path=Path(settings.models_dir) / entry["weights"],
                classes_path=Path(settings.models_dir) / entry["classes"], class_to_group=entry["class_to_group"],
                every_n_frames=int(entry.get("every_n_frames", 1)), inference_max_width=settings.inference_max_width,
                person_gated=bool(entry.get("person_gated", False)),
            ))
        if entry.get("adapter") == "rfdetr_coco":
            adapters.append(RFDetrCocoAdapter(
                name=entry["name"], model=entry["model"], weights_path=Path(settings.models_dir) / entry["weights"],
                groups=groups, every_n_frames=int(entry.get("every_n_frames", 1)),
                inference_max_width=settings.inference_max_width,
            ))
    return DetectorBank(adapters)
