"""
#############################################################################
### Zone incident second-opinion check tests (B9.1, option b)
###
### @file test_zone_verification.py
### @author Sebastian Russo
### @date 2026
#############################################################################

Zone incidents (`restricted_entry`, `prolonged_presence`) get a deterministic second-opinion
check that is stored for traceability and display only. These tests show that exactly one
verification is stored, that the review priority comes from policy-v2 (P-1, P-2, P-3) whatever
the verdict is, that no model is called, and that a failed check never makes an incident
`analysis_incomplete`.
"""

#Third-party imports
import pytest
from sqlalchemy import select

from src.agents.candidates import CANDIDATE_RULES
from src.incidents.policy import priority_for
from src.models.enums import ObjectGroup
from src.orchestration.orchestrator import investigate_incident
from src.perception.bank import DetectorBank
from src.perception.fake import FakeDetector, PassthroughTracker
from src.pipeline.run_analysis import run_analysis
from src.redaction.redactor import FakeRedactor
from src.resources.db.models import AgentFindingRecord, JobRecord, VerificationRecord
from src.verification.service import verify_incident
from src.verification.vision_client import StubVisionClient
from tests.conftest import prepare_uploaded_video
from tests.integration.test_phase3_pipeline import (  # pylint: disable=unused-import
    ZONE, api, clip_bytes, job_id, person_script, shared,
)
from tests.integration.test_phase5_pipeline import frames, incidents

ENTRY_ONLY_ZONE = {**ZONE, "rules": {"alert_on_entry": True, "dwell_threshold_seconds": None}}
PERSON = {"track_id": 7, "box": [100, 20, 130, 100], "confidence": 0.9}


class RaisingDetector(FakeDetector):
    """A second-opinion detector that fails on every call."""

    def detect(self, image_bgr, frame_number, min_confidence, person_boxes=None):
        raise RuntimeError("boom")


def second_opinion(kind: str):
    """Scripted second-opinion detectors for each verdict the check can produce."""
    if kind == "confirmed":
        return FakeDetector(frames([(0, 100, PERSON)]), name="verify", groups=[ObjectGroup.PERSON])
    if kind == "not_confirmed":  #Judges persons, finds none
        return FakeDetector({"frames": {}}, name="verify", groups=[ObjectGroup.PERSON])
    if kind == "inconclusive":  #Cannot judge persons
        return FakeDetector(frames([(0, 100, PERSON)]), name="verify", groups=[ObjectGroup.ANIMAL])
    return None  #unavailable


VERDICTS = ["confirmed", "not_confirmed", "inconclusive", "unavailable"]
CASES = {  #name: (zone, person stay, rule, priority, policy)
    "prolonged_medium": (ZONE, (20, 50), "prolonged_presence", "medium", "P-2"),
    "prolonged_high": (ZONE, (20, 70), "prolonged_presence", "high", "P-1"),
    "entry_low": (ENTRY_ONLY_ZONE, (20, 50), "restricted_entry", "low", "P-3"),
}


def zone_incident(api, db_session, clip, case):  # pylint: disable=redefined-outer-name
    zone, (first, last), rule, _, _ = CASES[case]
    sid = api.post("/api/sessions", json={"name": "S", "camera_id": "SIM-CAM-01"}).json()["session_id"]
    api.post(f"/api/sessions/{sid}/video", files={"file": ("a.mp4", clip, "video/mp4")})
    prepare_uploaded_video(sid, db_session)
    api.put(f"/api/sessions/{sid}/zones", json={"zones": [zone]})
    run_id = api.post(f"/api/sessions/{sid}/analyze", json={"sampling_fps": 5}).json()["run_id"]
    run_analysis(shared(db_session), run_id, job_id(db_session, run_id), FakeRedactor(),
                 DetectorBank([FakeDetector(person_script(first, last))]), lambda cfg: PassthroughTracker())
    (incident,) = [i for i in incidents(db_session, run_id) if i.rule_id == rule]
    return incident


def verifications(db_session, incident_id):
    return db_session.execute(select(VerificationRecord).where(VerificationRecord.incident_id == incident_id)
                              ).scalars().all()


@pytest.mark.parametrize("case", list(CASES))
@pytest.mark.parametrize("kind", VERDICTS)
def test_zone_incident_gets_one_display_only_check_and_policy_v2_decides_priority(  # pylint: disable=redefined-outer-name
        api, db_session, clip_bytes, case, kind):
    _, _, rule, priority, policy = CASES[case]
    incident = zone_incident(api, db_session, clip_bytes, case)
    assert incident.rule_id == rule and incident.review_priority == priority and incident.priority_provisional
    vlm = StubVisionClient([])
    assert verify_incident(db_session, incident.incident_id, second_opinion(kind), vlm) == kind
    assert not vlm.calls  #Deterministic only: the vision-language model is never called for a zone incident
    db_session.refresh(incident)
    (record,) = verifications(db_session, incident.incident_id)
    assert (record.verdict, record.method, record.model) == (kind, "crop_redetect", None)
    assert record.generation["method"] == "deterministic" and incident.verification_id == record.verification_id
    assert record.visible_evidence[0].startswith("Second detector: ")
    assert incident.review_priority == priority and incident.priority_provisional  #Untouched by the verdict
    assert incident.status == "pending_analysis"
    assert verify_incident(db_session, incident.incident_id, second_opinion(kind), vlm) == kind  #Idempotent
    assert len(verifications(db_session, incident.incident_id)) == 1

    assert investigate_incident(db_session, incident.incident_id, None) == "awaiting_human_review"
    db_session.refresh(incident)
    assert incident.review_priority == priority and not incident.priority_provisional
    detail = api.get(f"/api/incidents/{incident.incident_id}").json()
    risk = next(f for f in detail["findings"] if f["agent_name"] == "safety_risk_assessment")
    assert (risk["output"]["review_priority"], risk["output"]["policy_id"]) == (priority, policy)
    assert [v["verdict"] for v in detail["verifications"]] == [kind]
    assert "visual_verification" not in [f["agent_name"] for f in detail["findings"]]  #Display record only


def test_a_confirmed_check_records_the_entry_frame_of_the_track(api, db_session, clip_bytes):  # pylint: disable=redefined-outer-name
    incident = zone_incident(api, db_session, clip_bytes, "prolonged_medium")
    verify_incident(db_session, incident.incident_id, second_opinion("confirmed"), None)
    (record,) = verifications(db_session, incident.incident_id)
    assert [f["frame_number"] for f in record.evidence_frames] == [20]  #Entry at 4.0 s, 5 fps
    assert record.visible_evidence == ["Second detector: confirmed (1 of 1 crops)."]
    assert record.object_description == "Second-opinion check of the tracked person detection: confirmed."


def test_a_failed_check_is_stored_as_unavailable_and_the_incident_stays_complete(api, db_session, clip_bytes):  # pylint: disable=redefined-outer-name
    incident = zone_incident(api, db_session, clip_bytes, "prolonged_medium")
    broken = RaisingDetector(frames([(0, 100, PERSON)]), name="verify", groups=[ObjectGroup.PERSON])
    assert verify_incident(db_session, incident.incident_id, broken, None) == "unavailable"
    (record,) = verifications(db_session, incident.incident_id)
    assert record.verdict == "unavailable" and record.generation["fallback_reason"] == "check_error"
    assert investigate_incident(db_session, incident.incident_id, None) == "awaiting_human_review"
    statuses = db_session.execute(select(AgentFindingRecord.status).where(
        AgentFindingRecord.incident_id == incident.incident_id)).scalars().all()
    assert statuses == ["completed"] * 4


def test_a_missing_second_detector_is_unavailable_with_a_reason(api, db_session, clip_bytes):  # pylint: disable=redefined-outer-name
    incident = zone_incident(api, db_session, clip_bytes, "entry_low")
    assert verify_incident(db_session, incident.incident_id, None, None) == "unavailable"
    (record,) = verifications(db_session, incident.incident_id)
    assert record.generation["fallback_reason"] == "detector_unavailable"


def test_zone_incident_alert_text_is_unchanged_by_the_check(api, db_session, clip_bytes):  # pylint: disable=redefined-outer-name
    incident = zone_incident(api, db_session, clip_bytes, "prolonged_medium")
    verify_incident(db_session, incident.incident_id, second_opinion("not_confirmed"), None)
    db_session.refresh(incident)
    alert = api.get("/api/alerts").json()["items"][0]
    assert "Automated check" not in alert["message"] and alert["incident_id"] == incident.incident_id


def test_every_incident_opening_still_queues_one_verify_job(api, db_session, clip_bytes):  # pylint: disable=redefined-outer-name
    incident = zone_incident(api, db_session, clip_bytes, "prolonged_medium")
    jobs = db_session.execute(select(JobRecord.type).where(JobRecord.incident_id == incident.incident_id)).scalars().all()
    assert sorted(jobs) == ["investigate_incident", "verify_incident"]


@pytest.mark.parametrize("rule", ["restricted_entry", "prolonged_presence"])
def test_policy_v2_ignores_the_verdict_for_zone_rules(rule):
    assert rule not in CANDIDATE_RULES
    results = {priority_for(rule, measured=10.0, threshold=5.0, verdict=v, detector_confidence=c)
               for v in VERDICTS for c in (0.0, 0.4, 0.9)}
    assert len(results) == 1
