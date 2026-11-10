"""
#############################################################################
### Phase 8 redaction setting tests
###
### @file test_phase8_redaction.py
### @author Sebastian Russo
### @date 2026
#############################################################################

The face detector must see enough pixels. At width 640 a 1080p frame loses most small faces (Phase 8
measurement), so the width is a setting that defaults to 1920 and reaches the detector through the
factory. There is no setting that turns redaction off.
"""

#Third-party imports
import pytest

from src.core_specs.configuration.settings import Settings, get_settings
from src.redaction import factory


def test_default_width_matches_the_largest_stored_frame():
    from src.resources.storage import frame_store  # pylint: disable=import-outside-toplevel
    assert Settings().redaction_inference_width == frame_store.MAX_WIDTH == 1280


def test_default_face_score_favors_blurring_too_much_over_too_little():
    assert Settings().redaction_face_score == 0.3


def test_width_is_limited_to_a_sane_range(monkeypatch):
    monkeypatch.setenv("REDACTION_INFERENCE_WIDTH", "100")
    with pytest.raises(ValueError):
        Settings()


def test_factory_passes_the_width_to_the_detector(monkeypatch):
    model = get_settings().face_model_path
    from pathlib import Path  # pylint: disable=import-outside-toplevel
    if not Path(model).is_file():
        pytest.skip("face model not installed")
    monkeypatch.setenv("REDACTION_INFERENCE_WIDTH", "1280")
    get_settings.cache_clear()
    try:
        redactor = factory.build_redactor()
        assert redactor._faces._width == 1280  # pylint: disable=protected-access
        assert redactor._faces._score == 0.3  # pylint: disable=protected-access
    finally:
        get_settings.cache_clear()


def test_no_setting_disables_redaction():
    names = {name.lower() for name in Settings.model_fields}
    assert not [n for n in names if "redact" in n and any(w in n for w in ("disable", "enabled", "off", "skip", "bypass"))]
