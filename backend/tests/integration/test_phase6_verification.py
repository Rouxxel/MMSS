"""
#############################################################################
### Phase 6 verification and alert tests
###
### @file test_phase6_verification.py
### @author Sebastian Russo
### @date 2026
#############################################################################

Scripted candidate (a bladed-object candidate) from pipeline run to verification, alert,
investigation and report: confirmed (S-12), inconclusive (S-14), unusable model output (S-15),
the optional webhook (S-22), and the rules that a verdict never changes incident status and
never lowers the priority below low (INV-19).
"""

#Native imports
import json
import threading
from http.server import BaseHTTPRequestHandler, HTTPServer

#Third-party imports
import pytest
from sqlalchemy import select

from src.core_specs.configuration.settings import get_settings
from src.models.alert import AlertAck
from src.models.enums import ObjectGroup
from src.orchestration.orchestrator import investigate_incident
from src.perception.fake import FakeDetector
from src.resources.db.models import AlertRecord, AnalysisRunRecord, JobRecord, VerificationRecord
from src.services import alerts_service
from src.verification.service import verify_incident
from src.verification.vision_client import StubVisionClient
from tests.integration.test_phase5_pipeline import analyze, api, clip_bytes, frames, incidents  # pylint: disable=unused-import

KNIFE = {"group": "bladed_candidate", "class": "knife", "track_id": 9, "box": [100, 60, 140, 100], "confidence": 0.8}
VALID_NOT_CONFIRMED = {"verdict": "not_confirmed", "object_description": "A dark rectangular tool handle.",
                       "confidence": "medium", "visible_evidence": ["Straight edges"], "alternative_explanations": []}
VALID_CONFIRMED = {"verdict": "confirmed", "object_description": "A slim metal object with a handle.",
                   "confidence": "high", "visible_evidence": ["Handle and blade shape"], "alternative_explanations": []}


def candidate(api, db_session, clip):  # pylint: disable=redefined-outer-name
    general = FakeDetector(frames([(10, 50, KNIFE)]), groups=[ObjectGroup.BLADED_CANDIDATE])
    _, run_id = analyze(api, db_session, clip, [general])
    (incident,) = [i for i in incidents(db_session, run_id) if i.rule_id == "weapon_candidate"]
    return run_id, incident


def second_opinion(confidence: float = 0.7, groups=None) -> FakeDetector:
    return FakeDetector(frames([(0, 100, {**KNIFE, "confidence": confidence})]), name="verify",
                        groups=groups or [ObjectGroup.BLADED_CANDIDATE])


def alert_of(db_session, incident_id):
    return db_session.execute(select(AlertRecord).where(AlertRecord.incident_id == incident_id)).scalar_one_or_none()


def test_opening_a_candidate_queues_a_verify_job(api, db_session, clip_bytes):  # pylint: disable=redefined-outer-name
    _, incident = candidate(api, db_session, clip_bytes)
    jobs = db_session.execute(select(JobRecord.type).where(JobRecord.incident_id == incident.incident_id)).scalars().all()
    assert sorted(jobs) == ["investigate_incident", "verify_incident"]


def test_s12_confirmed_candidate_is_high_with_an_urgent_alert(api, db_session, clip_bytes):  # pylint: disable=redefined-outer-name
    _, incident = candidate(api, db_session, clip_bytes)
    assert verify_incident(db_session, incident.incident_id, second_opinion(0.7), None) == "confirmed"
    db_session.refresh(incident)
    assert incident.review_priority == "high" and incident.status == "pending_analysis"  #Status untouched (INV-19)
    alert = alert_of(db_session, incident.incident_id)
    assert alert.level == "urgent" and incident.alert_id == alert.alert_id
    assert alert.message.startswith("Review recommended (urgent): possible bladed object at SIM-CAM-01")
    assert "Automated check: confirmed. Human review required." in alert.message
    assert investigate_incident(db_session, incident.incident_id, None) == "awaiting_human_review"
    detail = api.get(f"/api/incidents/{incident.incident_id}").json()
    assert detail["incident"]["review_priority"] == "high"
    assert [f["agent_name"] for f in detail["findings"]][0] == "visual_verification"
    assert len(detail["findings"]) == 5 and detail["verifications"][0]["verdict"] == "confirmed"
    assert detail["alerts"][0]["level"] == "urgent"
    assert investigate_incident(db_session, incident.incident_id, None) == "awaiting_human_review"  #Idempotent
    markdown = api.get(f"/api/incidents/{incident.incident_id}/report", params={"format": "markdown"}).text
    assert "## Automated check (Observed)" in markdown and "Verdict: confirmed" in markdown


def test_s14_candidate_the_second_detector_cannot_judge_is_inconclusive_and_medium(api, db_session, clip_bytes):  # pylint: disable=redefined-outer-name
    _, incident = candidate(api, db_session, clip_bytes)
    assert verify_incident(db_session, incident.incident_id, second_opinion(groups=[ObjectGroup.ANIMAL]), None) \
        == "inconclusive"
    db_session.refresh(incident)
    alert = alert_of(db_session, incident.incident_id)
    assert incident.review_priority == "medium" and alert.level == "notice"
    assert alert.message.endswith("Automated check: inconclusive.")


def test_s15_model_output_that_is_invalid_twice_is_unavailable_and_the_alert_still_goes_out(api, db_session, clip_bytes):  # pylint: disable=redefined-outer-name
    _, incident = candidate(api, db_session, clip_bytes)
    bad = {**VALID_CONFIRMED, "object_description": "A suspicious knife held by an intruder."}
    stub = StubVisionClient([bad, bad])
    assert verify_incident(db_session, incident.incident_id, None, stub) == "unavailable"
    assert len(stub.calls) == 2 and stub.calls[1]["extra"]["previous_violations"]  #One retry with the violations
    record = db_session.execute(select(VerificationRecord)).scalars().one()
    assert record.method == "crop_redetect" and record.generation["fallback_reason"].startswith("grounding:")
    db_session.refresh(incident)
    assert incident.review_priority == "medium" and alert_of(db_session, incident.incident_id).level == "notice"


def test_vision_answer_is_merged_and_only_redacted_crops_are_sent(api, db_session, clip_bytes):  # pylint: disable=redefined-outer-name
    _, incident = candidate(api, db_session, clip_bytes)
    stub = StubVisionClient([VALID_CONFIRMED])
    assert verify_incident(db_session, incident.incident_id, second_opinion(0.7), stub) == "confirmed"
    assert 1 <= stub.calls[0]["crops"] <= 3
    record = db_session.execute(select(VerificationRecord)).scalars().one()
    assert record.method == "vlm" and record.generation["method"] == "vlm"
    assert record.visible_evidence[0].startswith("Second detector: confirmed")


def test_inv19_a_not_confirmed_verdict_never_dismisses_or_drops_below_low(api, db_session, clip_bytes):  # pylint: disable=redefined-outer-name
    _, incident = candidate(api, db_session, clip_bytes)
    stub = StubVisionClient([VALID_NOT_CONFIRMED])
    assert verify_incident(db_session, incident.incident_id, None, stub) == "not_confirmed"
    db_session.refresh(incident)
    assert incident.review_priority == "low" and incident.status == "pending_analysis"
    assert alert_of(db_session, incident.incident_id) is None  #Low is below the default alert minimum
    assert investigate_incident(db_session, incident.incident_id, None) == "awaiting_human_review"  #Still reviewable


def test_acknowledging_an_alert_does_not_change_the_incident(api, db_session, clip_bytes):  # pylint: disable=redefined-outer-name
    _, incident = candidate(api, db_session, clip_bytes)
    verify_incident(db_session, incident.incident_id, second_opinion(0.7), None)
    alert = alert_of(db_session, incident.incident_id)
    listed = api.get("/api/alerts").json()["items"]
    assert [a["alert_id"] for a in listed] == [alert.alert_id] and listed[0]["status"] == "active"
    assert api.get("/api/stats").json()["active_alerts"] == 1
    reply = api.post(f"/api/alerts/{alert.alert_id}/ack", json={"reviewer_name": "Demo operator", "note": "Seen."})
    assert reply.status_code == 200 and reply.json()["status"] == "acknowledged"
    assert reply.json()["acknowledged_by"] == "Demo operator"
    db_session.refresh(incident)
    assert incident.status == "pending_analysis"
    assert api.get("/api/stats").json()["active_alerts"] == 0
    assert alerts_service.acknowledge(db_session, alert.alert_id, AlertAck(reviewer_name="B")).acknowledged_by == "B"


class _Receiver(BaseHTTPRequestHandler):
    bodies: list = []

    def do_POST(self):  # pylint: disable=invalid-name
        length = int(self.headers.get("Content-Length", 0))
        _Receiver.bodies.append(json.loads(self.rfile.read(length)))
        self.send_response(200)
        self.end_headers()

    def log_message(self, *args):  # pylint: disable=arguments-differ
        return


@pytest.fixture()
def receiver(monkeypatch):
    _Receiver.bodies = []
    server = HTTPServer(("127.0.0.1", 0), _Receiver)
    threading.Thread(target=server.serve_forever, daemon=True).start()
    monkeypatch.setenv("ALERT_WEBHOOK_URL", f"http://127.0.0.1:{server.server_port}/hook")
    get_settings.cache_clear()
    yield _Receiver
    server.shutdown()
    get_settings.cache_clear()


def enable_webhook(db_session, run_id, enabled: bool):
    run = db_session.get(AnalysisRunRecord, run_id)
    run.config = {**run.config, "alerts": {**run.config["alerts"], "webhook_enabled": enabled}}
    db_session.commit()


def test_s22_webhook_off_sends_nothing_and_on_sends_exactly_one_post(api, db_session, clip_bytes, receiver):  # pylint: disable=redefined-outer-name
    run_id, incident = candidate(api, db_session, clip_bytes)
    enable_webhook(db_session, run_id, False)
    verify_incident(db_session, incident.incident_id, second_opinion(0.7), None)
    assert receiver.bodies == []  #Configured URL but disabled for the run: zero requests
    db_session.delete(alert_of(db_session, incident.incident_id))
    db_session.commit()
    enable_webhook(db_session, run_id, True)
    alerts_service.sync_alert(db_session, incident.incident_id)
    alerts_service.sync_alert(db_session, incident.incident_id)  #An update never posts again
    (body,) = receiver.bodies
    alert = alert_of(db_session, incident.incident_id)
    assert body["text"] == alert.message and body["level"] == "urgent" and body["incident_id"] == incident.incident_id
    assert [c["channel"] for c in alert.channels] == ["in_app", "webhook"] and alert.channels[1]["delivered"] is True
