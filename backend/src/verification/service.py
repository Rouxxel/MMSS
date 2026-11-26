"""
#############################################################################
### Verification service
###
### @file service.py
### @author Sebastian Russo
### @date 2026
#############################################################################

Logic of the `verify_incident` job. For a candidate incident it picks up to three stored
(already redacted) frames, runs the second-opinion detector on in-memory crops and, when
configured, asks a vision-language model about the same crops. The two results are merged into
one stored verification and one `visual_verification` finding. The verdict only describes the
object: it may update the provisional review priority through the fixed policy (never below
low) and it never creates, dismisses or changes the status of an incident. Afterwards the
incident's alert is created or updated from a fixed template.

Zone incidents (`restricted_entry`, `prolonged_presence`) get a deterministic second-opinion
check only: the detector re-detects the tracked object in a padded crop of the entry frame.
The stored verification is for traceability and display. It is never read by the review
priority policy, never calls the vision-language model, and a failed check is stored as
`unavailable` without affecting the incident.
"""

#Native imports
import time
from datetime import datetime, timezone
from typing import Optional

#Third-party imports
import cv2
import numpy as np
from sqlalchemy import select
from sqlalchemy.orm import Session as DbSession

#Other files imports
from src.agents.candidates import CANDIDATE_RULES, phrase
from src.incidents.policy import priority_for
from src.llm.client import LLMError
from src.models.common import FrameRef, Generation
from src.models.enums import (
    AgentName, AgentStatus, GenerationMethod, InterpretationConfidence, ObjectGroup, RecommendedNextStep,
)
from src.models.finding import AgentFinding, Interpretation
from src.orchestration import builders
from src.perception.types import Detector
from src.redaction.redactor import load_stored_frame
from src.redaction.types import PixelBox, RedactedFrame
from src.resources.db.models import AgentFindingRecord, DetectionRecord, IncidentRecord, VerificationRecord
from src.resources.storage import frame_store
from src.services import alerts_service
from src.utils.custom_logger import log_handler
from src.utils.ids import new_id
from src.verification.answer import VerificationAnswer, validate_answer
from src.verification.verifiers import CropVerdict, crop_redetect, merge_verdicts
from src.verification.vision_client import PROMPT_VERSION, AnswerCache, CandidateInfo, RateLimiter, VisionClient

VERSION = "verify-v1"
ZONE_RULES = ("restricted_entry", "prolonged_presence")
MAX_FRAMES = 3
VERDICT_TEXT = {"confirmed": "confirmed", "not_confirmed": "not confirmed", "inconclusive": "inconclusive",
                "unavailable": "unavailable"}


def pick_frames(observed: dict[int, float]) -> list[int]:
    """Best-confidence, first and last observed frame (deduplicated, at most three)."""
    if not observed:
        return []
    numbers = sorted(observed)
    best = max(numbers, key=lambda n: (observed[n], -n))
    return list(dict.fromkeys([best, numbers[0], numbers[-1]]))[:MAX_FRAMES]


def _load_frame(session_id: str, run_id: str, number: int, timestamp: float) -> Optional[RedactedFrame]:
    """A stored frame as a RedactedFrame (stored frames were redacted before they were written)."""
    raw = frame_store.read_frame(session_id, run_id, number)
    if raw is None:
        return None
    image = cv2.imdecode(np.frombuffer(raw, dtype=np.uint8), cv2.IMREAD_COLOR)
    return None if image is None else load_stored_frame(image, number, timestamp)


def _ask_model(vision: VisionClient, limiter: RateLimiter, crops: list[RedactedFrame], info: CandidateInfo
               ) -> tuple[Optional[VerificationAnswer], Optional[str], int]:
    """One attempt plus one retry with the violations. Returns (answer, fallback_reason, latency_ms)."""
    if not limiter.allow():
        return None, "rate_limited", 0
    started = time.perf_counter()
    extra: Optional[dict] = None
    reason = "llm_error"
    for _ in range(2):
        try:
            answer = vision.verify(crops, info, extra)
        except LLMError as exc:
            reason = "grounding:schema" if "schema" in str(exc) else "llm_error"
            if reason == "llm_error":
                break  #Timeouts and transport errors are not retried
            extra = {"previous_violations": ["schema"]}
            continue
        codes = validate_answer(answer)
        if not codes:
            return answer, None, int((time.perf_counter() - started) * 1000)
        reason, extra = f"grounding:{codes[0]}", {"previous_violations": codes}
    return None, reason, int((time.perf_counter() - started) * 1000)


def verify_incident(db: DbSession, incident_id: str, detector: Optional[Detector], vision: Optional[VisionClient],
                    limiter: Optional[RateLimiter] = None, cache: Optional[AnswerCache] = None) -> Optional[str]:
    """Run the verification of one incident. Returns the verdict, or None for incidents of unknown rules."""
    incident = db.get(IncidentRecord, incident_id)
    if incident is None:
        raise ValueError("incident not found")
    if incident.rule_id not in CANDIDATE_RULES and incident.rule_id not in ZONE_RULES:
        alerts_service.sync_alert(db, incident_id)
        return None
    existing = db.execute(select(VerificationRecord.verdict).where(VerificationRecord.incident_id == incident_id)
                          ).scalars().first()
    if existing is not None:  #Never verify the same incident twice
        alerts_service.sync_alert(db, incident_id)
        return existing
    if incident.rule_id in ZONE_RULES:  #Display-only, deterministic check: no model call, no priority change
        return _verify_zone_incident(db, incident, detector)

    data = builders.load_incident_data(db, incident_id)
    rule = data.rules[0]
    width, height = builders.frame_size(db, data.run)
    rows = builders.candidate_rows(db, incident, data.available_frames, width, height)
    stamps = {s.frame_number: s.timestamp for s in data.samples}
    items: list[tuple[RedactedFrame, PixelBox]] = []
    used: list[int] = []
    for number in pick_frames({n: r.confidence for n, r in rows.items()}):
        frame = _load_frame(incident.session_id, incident.run_id, number, stamps.get(number, incident.start_seconds))
        if frame is None:
            continue
        scale = frame.image.shape[1] / float(width)  #Stored frames may be downscaled
        row = rows[number]
        items.append((frame, PixelBox(row.x1 * scale, row.y1 * scale, row.x2 * scale, row.y2 * scale)))
        used.append(number)

    group = ObjectGroup(rule.object_group)
    crop = crop_redetect(detector, group, items)
    answer, fallback, latency = None, None, 0
    info = CandidateInfo(incident.subject_key, rule.object_group or "", rule.class_name or "", phrase(rule))
    cached = cache.get(incident.run_id, incident.subject_key) if cache else None
    if vision is not None and items:
        if cached is not None:
            answer = cached
        else:
            tight = [_as_frame(frame_store.crop_image(f, b, 0.5), f) for f, b in items]  #Crops of redacted frames
            answer, fallback, latency = _ask_model(vision, limiter or RateLimiter(60), tight, info)
            if answer is not None and cache is not None:
                cache.put(incident.run_id, incident.subject_key, answer)
    verdict = merge_verdicts(crop.verdict, answer.verdict if answer else None)
    _store(db, incident, rule, crop, answer, vision, fallback, latency, verdict, used)
    log_handler.info(f"Verification done incident_id={incident_id} verdict={verdict} frames={len(used)}")
    return verdict


def _detector_line(crop: Optional[CropVerdict]) -> str:
    """'Second detector: confirmed (1 of 1 crops).' Fixed wording."""
    if crop is None:
        return f"Second detector: {VERDICT_TEXT['unavailable']}."
    return (f"Second detector: {VERDICT_TEXT[crop.verdict]}"
            + (f" ({crop.crops_matched} of {crop.crops_checked} crops)." if crop.crops_checked else "."))


def _entry_detection(db: DbSession, incident: IncidentRecord, data: builders.IncidentData
                     ) -> tuple[Optional[DetectionRecord], float]:
    """The tracked box on the entry frame (or the first observed frame of the stay) and that frame's time."""
    entry = next((e for e in data.events if e.event_type == "zone_entry"), None)
    numbers = [s.frame_number for s in data.samples if s.observed]
    if entry is not None and entry.frame_number is not None:
        numbers.insert(0, entry.frame_number)
    if not numbers:
        return None, incident.start_seconds
    rows = {d.frame_number: d for d in db.execute(select(DetectionRecord).where(
        DetectionRecord.run_id == incident.run_id, DetectionRecord.track_id == incident.track_id,
        DetectionRecord.frame_number.in_(numbers)).order_by(DetectionRecord.confidence)).scalars()}
    number = next((n for n in numbers if n in rows), None)
    if number is None:
        return None, incident.start_seconds
    stamps = {s.frame_number: s.timestamp for s in data.samples}
    return rows[number], stamps.get(number, incident.start_seconds)


def _verify_zone_incident(db: DbSession, incident: IncidentRecord, detector: Optional[Detector]) -> str:
    """Second-opinion check of the tracked object on the entry frame of a zone incident.

    Display-only: the verdict is stored for traceability and never read by `priority_for`, never
    sent to a model and never changes the incident. Any failure is stored as `unavailable`.
    """
    crop: Optional[CropVerdict] = None
    row: Optional[DetectionRecord] = None
    reason: Optional[str] = None
    try:
        data = builders.load_incident_data(db, incident.incident_id)
        width, _ = builders.frame_size(db, data.run)
        row, stamp = _entry_detection(db, incident, data)
        frame = (_load_frame(incident.session_id, incident.run_id, row.frame_number, stamp)
                 if row is not None else None)
        if row is None or frame is None:
            reason = "frame_unavailable"
        else:
            scale = frame.image.shape[1] / float(width)  #Stored frames may be downscaled
            box = PixelBox(row.x1 * scale, row.y1 * scale, row.x2 * scale, row.y2 * scale)
            crop = crop_redetect(detector, ObjectGroup(row.object_group), [(frame, box)])
    except Exception as exc:  # pylint: disable=broad-exception-caught
        db.rollback()
        crop, reason = None, "check_error"
        log_handler.warning(f"Zone verification failed incident_id={incident.incident_id} error={type(exc).__name__}")
    verdict = crop.verdict if crop is not None else "unavailable"
    if crop is not None and crop.verdict == "unavailable":
        reason = "detector_unavailable"
    subject = f"tracked {row.class_name} detection" if row is not None else "tracked detection"
    verification_id = new_id("ver")
    frames = ([FrameRef(run_id=incident.run_id, frame_number=row.frame_number).model_dump(mode="json")]
              if row is not None and crop is not None else [])
    db.add(VerificationRecord(
        verification_id=verification_id, incident_id=incident.incident_id, method="crop_redetect", model=None,
        verdict=verdict, confidence=None,
        object_description=f"Second-opinion check of the {subject}: {VERDICT_TEXT[verdict]}.",
        visible_evidence=[_detector_line(crop)], alternative_explanations=[], evidence_frames=frames,
        generation=Generation(method=GenerationMethod.DETERMINISTIC, fallback_reason=reason).model_dump(mode="json"),
    ))
    incident.verification_id = verification_id  #Priority, status and title are left untouched on purpose
    db.commit()
    alerts_service.sync_alert(db, incident.incident_id)
    log_handler.info(f"Zone verification done incident_id={incident.incident_id} verdict={verdict}")
    return verdict


def _as_frame(image: np.ndarray, source: RedactedFrame) -> RedactedFrame:
    """A crop of a redacted frame is still redacted: re-wrap it through the stored-frame loader."""
    return load_stored_frame(image, source.frame_number, source.timestamp_seconds)


def _store(db, incident, rule, crop, answer, vision, fallback, latency, verdict, used) -> None:  # pylint: disable=too-many-arguments,too-many-positional-arguments
    """Write the merged verification, its finding, the provisional priority and the alert."""
    now = datetime.now(timezone.utc)
    detector_line = _detector_line(crop)
    if answer is not None:
        generation = Generation(method=GenerationMethod.VLM, model=getattr(vision, "model", None),
                                prompt_version=PROMPT_VERSION, latency_ms=latency)
        description, confidence = answer.object_description, answer.confidence
        evidence = [detector_line, *answer.visible_evidence][:5]
        alternatives = list(answer.alternative_explanations)
    else:
        generation = Generation(method=GenerationMethod.DETERMINISTIC, fallback_reason=fallback)
        description = f"Second-opinion check of the {phrase(rule)}: {VERDICT_TEXT[verdict]}."
        confidence, evidence, alternatives = None, [detector_line], []
    frames = [FrameRef(run_id=incident.run_id, frame_number=n).model_dump(mode="json") for n in used]
    verification_id = new_id("ver")
    db.add(VerificationRecord(
        verification_id=verification_id, incident_id=incident.incident_id,
        method="vlm" if answer is not None else "crop_redetect", model=getattr(vision, "model", None) if answer else None,
        verdict=verdict, confidence=confidence, object_description=description, visible_evidence=evidence,
        alternative_explanations=alternatives, evidence_frames=frames, generation=generation.model_dump(mode="json"),
    ))
    uncertainties = [] if verdict == "confirmed" else [
        f"The automated check was {VERDICT_TEXT[verdict]}; the candidate has not been verified."]
    finding = AgentFinding(
        finding_id=new_id("fnd"), incident_id=incident.incident_id, agent_name=AgentName.VISUAL_VERIFICATION,
        agent_version=VERSION, status=AgentStatus.COMPLETED, input_event_ids=list(incident.event_ids[:1]),
        interpretations=([Interpretation(text=description, basis_event_ids=list(incident.event_ids[:1]),
                                         confidence=InterpretationConfidence(confidence))]
                         if answer is not None and incident.event_ids else []),
        uncertainties=uncertainties, evidence_frames=[FrameRef.model_validate(f) for f in frames],
        recommended_next_step=RecommendedNextStep.HUMAN_REVIEW_RECOMMENDED,
        output={"verdict": verdict, "method": "vlm" if answer is not None else "crop_redetect",
                "detector_verdict": crop.verdict, "crops_checked": crop.crops_checked},
        generation=generation, created_at=now,
    )
    db.add(AgentFindingRecord(
        finding_id=finding.finding_id, incident_id=incident.incident_id, step=0, agent_name="visual_verification",
        agent_version=VERSION, status="completed", body=finding.model_dump(mode="json")))
    incident.verification_id = verification_id
    if incident.priority_provisional:  #A verdict only updates the provisional priority, through the fixed policy
        incident.review_priority, _ = priority_for(
            incident.rule_id, verdict=verdict, detector_confidence=rule.peak_confidence or 0.0,
            label_class=rule.class_name)
    db.commit()
    alerts_service.sync_alert(db, incident.incident_id)
