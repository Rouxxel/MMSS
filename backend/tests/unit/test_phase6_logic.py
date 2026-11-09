"""
#############################################################################
### Phase 6 logic tests
###
### @file test_phase6_logic.py
### @author Sebastian Russo
### @date 2026
#############################################################################

Pure and in-memory parts of verification and alerts: alert templates (P-20), the verdict merge
table, the answer validator, the rate limiter and the answer cache, pick_frames, and the rule
that non-redacted frames are refused by the vision client and the crop functions (INV-17).
"""

#Third-party imports
import numpy as np
import pytest

from src.alerts.templates import alert_level, render_alert
from src.llm.client import LLMError
from src.models.enums import ObjectGroup
from src.redaction.redactor import load_stored_frame
from src.redaction.types import PixelBox
from src.resources.storage.frame_store import crop_image, data_url
from src.verification.answer import VerificationAnswer, validate_answer
from src.verification.service import pick_frames
from src.verification.verifiers import crop_redetect, merge_verdicts
from src.verification.vision_client import AnswerCache, CandidateInfo, RateLimiter, StubVisionClient

PROHIBITED = ("intruder", "suspect", "suspicious", "criminal", "threat", "dangerous", "armed", "weapon holder")


def test_p20_alert_templates_are_fixed_and_neutral():
    urgent = render_alert("urgent", "Possible bladed object", "SIM-CAM-01", "00:04.2", "confirmed")
    notice = render_alert("notice", "Smoke-like region", "SIM-CAM-01", "00:10.0", "inconclusive")
    zone = render_alert("notice", "Prolonged presence", "SIM-CAM-01", "00:31.0", None)
    assert urgent == ("Review recommended (urgent): possible bladed object at SIM-CAM-01, 00:04.2. "
                      "Automated check: confirmed. Human review required.")
    assert notice == "Review recommended: smoke-like region at SIM-CAM-01, 00:10.0. Automated check: inconclusive."
    assert "Automated check" not in zone
    for text in (urgent, notice, zone):
        assert not [t for t in PROHIBITED if t in text.lower()]


def test_user_entered_camera_text_is_cleaned_and_capped():
    text = render_alert("notice", "Animal detected: dog", "Cam\n\x00one " + "x" * 200, "00:01.0", None)
    assert "\n" not in text and "\x00" not in text and len(text) < 220


@pytest.mark.parametrize("priority,minimum,expected", [
    ("high", "medium", "urgent"), ("medium", "medium", "notice"), ("low", "medium", None),
    ("low", "low", "notice"), (None, "medium", None), ("medium", "high", None),
])
def test_alert_level(priority, minimum, expected):
    assert alert_level(priority, minimum) == expected


@pytest.mark.parametrize("det,vlm,expected", [
    ("confirmed", "confirmed", "confirmed"), ("confirmed", "not_confirmed", "inconclusive"),
    ("confirmed", "inconclusive", "inconclusive"), ("not_confirmed", "not_confirmed", "not_confirmed"),
    ("not_confirmed", "confirmed", "inconclusive"), ("not_confirmed", "inconclusive", "inconclusive"),
    ("inconclusive", "confirmed", "confirmed"), ("inconclusive", "not_confirmed", "not_confirmed"),
    ("unavailable", "confirmed", "confirmed"), ("unavailable", None, "unavailable"),
    ("confirmed", None, "confirmed"), ("not_confirmed", None, "not_confirmed"),
])
def test_merge_verdicts(det, vlm, expected):
    assert merge_verdicts(det, vlm) == expected


def answer(**changes) -> VerificationAnswer:
    base = {"verdict": "confirmed", "object_description": "A slim metal object.", "confidence": "high",
            "visible_evidence": ["Handle shape"], "alternative_explanations": ["A tool"]}
    return VerificationAnswer.model_validate({**base, **changes})


@pytest.mark.parametrize("text", [
    "An intruder with a knife", "A suspicious object", "Held by a man in a red jacket",
    "Seen at 00:12.0", "Belongs to anonymous track #4", "A dangerous blade",
])
def test_answer_validator_rejects_people_times_and_loaded_words(text):
    assert validate_answer(answer(object_description=text)) != []
    assert validate_answer(answer(visible_evidence=[text])) != []


def test_answer_validator_accepts_a_plain_object_description():
    assert validate_answer(answer()) == []


def test_rate_limiter_allows_the_budget_then_refills():
    now = [0.0]
    limiter = RateLimiter(2, clock=lambda: now[0])
    assert [limiter.allow() for _ in range(3)] == [True, True, False]
    now[0] = 31.0  #Two per minute: one token after 30 s
    assert limiter.allow() is True and limiter.allow() is False


def test_answer_cache_expires():
    now = [0.0]
    cache = AnswerCache(ttl_seconds=60, clock=lambda: now[0])
    cache.put("run_1", "k", "value")
    assert cache.get("run_1", "k") == "value" and cache.get("run_2", "k") is None
    now[0] = 61.0
    assert cache.get("run_1", "k") is None


def test_pick_frames_best_first_last_without_duplicates():
    assert pick_frames({}) == []
    assert pick_frames({10: 0.5}) == [10]
    assert pick_frames({10: 0.5, 15: 0.9, 20: 0.6, 25: 0.7}) == [15, 10, 25]


def test_inv17_raw_frames_are_refused_by_crops_and_the_vision_client():
    raw = np.zeros((40, 40, 3), dtype=np.uint8)
    box = PixelBox(5, 5, 20, 20)
    with pytest.raises(TypeError):
        crop_image(raw, box)  # type: ignore[arg-type]
    with pytest.raises(TypeError):
        data_url(raw)  # type: ignore[arg-type]
    with pytest.raises(TypeError):
        StubVisionClient([]).verify([raw], CandidateInfo("k", "bladed_candidate", "knife", "bladed-like object"))  # type: ignore[list-item]


def test_vision_stub_raises_when_it_has_no_reply():
    frame = load_stored_frame(np.zeros((40, 40, 3), dtype=np.uint8), 1, 0.2)
    with pytest.raises(LLMError):
        StubVisionClient([]).verify([frame], CandidateInfo("k", "bladed_candidate", "knife", "bladed-like object"))


def test_crop_redetect_without_a_detector_is_unavailable():
    frame = load_stored_frame(np.zeros((40, 40, 3), dtype=np.uint8), 1, 0.2)
    assert crop_redetect(None, ObjectGroup.BLADED_CANDIDATE, [(frame, PixelBox(5, 5, 20, 20))]).verdict == "unavailable"
