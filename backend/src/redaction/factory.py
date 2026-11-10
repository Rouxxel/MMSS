"""
#############################################################################
### Redactor factory
###
### @file factory.py
### @author Sebastian Russo
### @date 2026
#############################################################################

Builds the production redactor from settings and reports whether the face model is
available. There is no switch that disables redaction: when the model is missing
the caller must refuse to start (redaction-unavailable).
"""

#Native imports
from pathlib import Path

#Other files imports
from src.core_specs.configuration.settings import get_settings
from src.redaction.faces import YuNetFaceDetector
from src.redaction.redactor import Redactor


def face_model_available() -> bool:
    """True when the face model file exists and loads."""
    path = get_settings().face_model_path
    if not Path(path).is_file():
        return False
    try:
        YuNetFaceDetector(path)
    except Exception:  # pylint: disable=broad-exception-caught
        return False
    return True


def build_redactor() -> Redactor:
    """Create the redactor. Raises FileNotFoundError when the face model is missing."""
    settings = get_settings()
    return Redactor(
        faces=YuNetFaceDetector(settings.face_model_path, score_threshold=settings.redaction_face_score,
                                inference_width=settings.redaction_inference_width),
        padding=settings.redaction_padding,
        hold_frames=settings.redaction_hold_frames,
        plate_mode="model" if settings.plate_model else "fallback",
    )
