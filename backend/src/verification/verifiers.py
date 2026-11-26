"""
#############################################################################
### Verifiers
###
### @file verifiers.py
### @author Sebastian Russo
### @date 2026
#############################################################################

The second check of a candidate object. `CropRedetectVerifier` crops the candidate from a
redacted frame (in memory, never stored) and runs a second-opinion detector on the crop.
`merge_verdicts` combines it with the optional vision-language model answer. A verdict only
describes the object: it never creates, dismisses or changes the status of an incident.
"""

#Native imports
from dataclasses import dataclass
from pathlib import Path
from typing import Optional

#Other files imports
from src.core_specs.configuration.settings import get_settings
from src.perception.rfdetr_adapter import COCO_TO_REGISTRY, MODEL_CLASSES, RFDetrCocoAdapter
from src.perception.types import Detector
from src.redaction.types import PixelBox, RedactedFrame, require_redacted
from src.resources.storage.frame_store import crop_image
from src.models.enums import ObjectGroup
from src.utils.custom_logger import log_handler
from src.verification.vision_client import MAX_CROPS, OpenAICompatibleVisionClient, VisionClient

MIN_CONFIDENCE = 0.5
CROP_PADDING = 0.5
WEIGHTS_FILE = {"rfdetr-nano": "rf-detr-nano.pth", "rfdetr-small": "rf-detr-small.pth",
                "rfdetr-medium": "rf-detr-medium.pth"}
COVERED_GROUPS = frozenset(group for group, _ in COCO_TO_REGISTRY.values())  #Groups a COCO model can judge


@dataclass(frozen=True)
class CropVerdict:
    """Outcome of the crop re-detection."""

    verdict: str  #confirmed, not_confirmed, inconclusive or unavailable
    best_confidence: float
    crops_checked: int
    crops_matched: int


def crop_redetect(detector: Optional[Detector], group: ObjectGroup,
                  items: list[tuple[RedactedFrame, PixelBox]]) -> CropVerdict:
    """Re-detect the candidate in padded crops. Confirmed when at least half of the crops match."""
    if detector is None or not getattr(detector, "available", False):
        return CropVerdict("unavailable", 0.0, 0, 0)
    if group not in COVERED_GROUPS or group not in detector.groups:
        return CropVerdict("inconclusive", 0.0, 0, 0)  #Not judged by this detector: never a false "not confirmed"
    checked = matched = 0
    best = 0.0
    for frame, box in items[:MAX_CROPS]:
        crop = crop_image(require_redacted(frame), box, CROP_PADDING)  #INV-17: redacted pixels only
        checked += 1
        hits = [d for d in detector.detect(crop, frame.frame_number, MIN_CONFIDENCE)
                if d.object_group == group and d.confidence >= MIN_CONFIDENCE]
        if hits:
            matched += 1
            best = max(best, max(d.confidence for d in hits))
    if checked == 0:
        return CropVerdict("inconclusive", 0.0, 0, 0)
    if matched * 2 >= checked and matched > 0:
        return CropVerdict("confirmed", best, checked, matched)
    return CropVerdict("not_confirmed" if matched == 0 else "inconclusive", best, checked, matched)


def merge_verdicts(detector_verdict: str, vlm_verdict: Optional[str]) -> str:
    """Combine the detector verdict with the vision-language model verdict (None when it did not answer)."""
    if vlm_verdict is None:
        return detector_verdict
    if detector_verdict == "unavailable":
        return vlm_verdict
    if detector_verdict == "confirmed":
        return "confirmed" if vlm_verdict == "confirmed" else "inconclusive"
    if detector_verdict == "not_confirmed":
        return "not_confirmed" if vlm_verdict == "not_confirmed" else "inconclusive"
    return vlm_verdict  #Detector inconclusive: the model's verdict decides


def build_second_opinion() -> Optional[Detector]:
    """A COCO RF-DETR adapter for the crops: the configured model if its weights exist, else the nano one."""
    settings = get_settings()
    if not settings.verify_crop_redetect:
        return None
    for model in dict.fromkeys([settings.verify_model, "rfdetr-nano"]):
        path = Path(settings.models_dir) / WEIGHTS_FILE.get(model, "")
        if model in MODEL_CLASSES and path.is_file():
            #Person stays in: the zone-incident check re-detects the tracked person. Vehicles are not judged.
            groups = sorted(COVERED_GROUPS - {ObjectGroup.VEHICLE}, key=lambda g: g.value)
            return RFDetrCocoAdapter("verify", model, path, groups, every_n_frames=1)
    log_handler.warning("No weights for the second-opinion detector; crop re-detection is unavailable")
    return None


def build_vision_client() -> Optional[VisionClient]:
    """The vision-language client, or None unless it is enabled and a model is configured."""
    settings = get_settings()
    if not (settings.vlm_enabled and settings.vlm_model and settings.vlm_base_url):
        return None
    return OpenAICompatibleVisionClient(settings.vlm_base_url, settings.vlm_api_key.get_secret_value(),
                                        settings.vlm_model, settings.vlm_timeout_seconds)
