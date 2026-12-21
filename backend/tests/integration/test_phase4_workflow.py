"""
#############################################################################
### Phase 4 workflow tests
###
### @file test_phase4_workflow.py
### @author Sebastian Russo
### @date 2026
#############################################################################

The demo incident goes from a pipeline run to `awaiting_human_review` with findings, a
report and evidence frames, with and without the text model. Also: review rules, report
formats, agent failure handling (S-6), determinism (INV-11) and the job hand-off.
"""

#Native imports
from contextlib import contextmanager

#Third-party imports
import cv2
import numpy as np
import pytest
from sqlalchemy import select

from src.agents import behavior
from src.llm.client import StubClient
from src.models.enums import AgentStatus, ObjectGroup
from src.models.system import DetectorInfo
from src.orchestration.orchestrator import investigate_incident
from src.perception.bank import DetectorBank
from src.perception.fake import FakeDetector, PassthroughTracker
from src.pipeline.run_analysis import run_analysis
from src.redaction import factory as redaction_factory
from src.redaction.redactor import FakeRedactor
from src.resources.db.models import AgentFindingRecord, AnalysisRunRecord, IncidentRecord, JobRecord, ReportRecord
from src.services import detectors_service
from tests.conftest import prepare_uploaded_video

W, H, FPS = 160, 120, 5
ZONE = {
    "name": "Restricted", "polygon": [[0.5, 0.2], [0.95, 0.2], [0.95, 0.95], [0.5, 0.95]],
    "rules": {"alert_on_entry": False, "dwell_threshold_seconds": 4.0},
}
OUTSIDE_BOX, INSIDE_BOX = [10, 20, 40, 100], [100, 20, 130, 100]


@pytest.fixture(scope="session")
def clip_bytes(tmp_path_factory) -> bytes:
    path = tmp_path_factory.mktemp("clip4") / "c.mp4"
    writer = cv2.VideoWriter(str(path), cv2.VideoWriter_fourcc(*"mp4v"), float(FPS), (W, H))
    for i in range(100):
        writer.write(np.full((H, W, 3), 40 + i % 50, dtype=np.uint8))
    writer.release()
    return path.read_bytes()


@pytest.fixture()
def api(db_client, data_dir, monkeypatch):  # pylint: disable=unused-argument
    monkeypatch.setattr(redaction_factory, "face_model_available", lambda: True)
    monkeypatch.setattr(detectors_service, "list_detectors", lambda: [DetectorInfo(
        name="general", groups=[ObjectGroup.PERSON], model="rfdetr-nano", available=True, every_n_frames=1)])
    return db_client


def shared(db_session):
    @contextmanager
    def factory():
        yield db_session
    return factory


def script(first_inside=20, last_inside=50):
    return {"frames": {n: [{"track_id": 7, "box": INSIDE_BOX if first_inside <= n <= last_inside else OUTSIDE_BOX,
                            "confidence": 0.9}] for n in range(100)}}


def analyze(api, db_session, clip, body=None):
    """Create a session, run the pipeline with a scripted detector and return (sid, run_id)."""
    sid = api.post("/api/sessions", json={"name": "Warehouse simulation", "camera_id": "SIM-CAM-01",
                                          "location": "Dock"}).json()["session_id"]
    api.post(f"/api/sessions/{sid}/video", files={"file": ("a.mp4", clip, "video/mp4")})
    prepare_uploaded_video(sid, db_session)
    api.put(f"/api/sessions/{sid}/zones", json={"zones": [ZONE]})
    run_id = api.post(f"/api/sessions/{sid}/analyze", json={"sampling_fps": 5}).json()["run_id"]
    job_id = db_session.execute(select(JobRecord.job_id).where(JobRecord.run_id == run_id,
                                                              JobRecord.type == "analyze_run")).scalar_one()
    run_analysis(shared(db_session), run_id, job_id, FakeRedactor(), DetectorBank([FakeDetector(body or script())]),
                 lambda cfg: PassthroughTracker())
    return sid, run_id


def incident_of(db_session, run_id) -> IncidentRecord:
    return db_session.execute(select(IncidentRecord).where(IncidentRecord.run_id == run_id)).scalars().one()


"""HAND-OFF AND WORKFLOW-----------------------------------------------------------"""
def test_closing_an_incident_queues_one_investigation_job(api, db_session, clip_bytes):
    _, run_id = analyze(api, db_session, clip_bytes)
    incident = incident_of(db_session, run_id)
    jobs = db_session.execute(select(JobRecord).where(JobRecord.type == "investigate_incident",
                                                      JobRecord.run_id == run_id)).scalars().all()
    assert [j.incident_id for j in jobs] == [incident.incident_id] and jobs[0].status == "queued"
    assert incident.status == "pending_analysis" and incident.review_priority == "medium"
    assert db_session.get(AnalysisRunRecord, run_id).status == "investigating"
    status = api.get(f"/api/sessions/{incident.session_id}/status").json()
    assert status["status"] == "investigating" and status["incidents_pending_analysis"] == 1


def test_demo_incident_reaches_awaiting_review_without_the_text_model(api, db_session, clip_bytes):
    sid, run_id = analyze(api, db_session, clip_bytes)
    incident = incident_of(db_session, run_id)
    assert investigate_incident(db_session, incident.incident_id, None) == "awaiting_human_review"

    detail = api.get(f"/api/incidents/{incident.incident_id}").json()
    assert detail["incident"]["status"] == "awaiting_human_review"
    assert detail["incident"]["review_priority"] == "medium" and detail["incident"]["priority_provisional"] is False
    assert [f["agent_name"] for f in detail["findings"]] == [
        "vision_analysis", "behavior_analysis", "safety_risk_assessment", "incident_investigator"]
    assert all(f["status"] == "completed" for f in detail["findings"])
    assert detail["report_available"] is True and detail["reviews"] == []
    assert detail["incident"]["summary"].startswith("Prolonged presence in configured zone: Restricted. Anonymous track #7")
    assert detail["incident"]["summary_provenance"] == "template_fallback"
    assert detail["incident"]["uncertainties"][-1] == "The video does not establish whether the person was authorized to be in the area."
    assert [r["frame_number"] for r in detail["incident"]["evidence_frames"]][:3] == [20, 40, 51]

    report = api.get(f"/api/incidents/{incident.incident_id}/report").json()
    assert report["review_priority"] == "medium" and report["limitations"].startswith("This report describes observable events")
    assert [t["description"] for t in report["timeline"]][1:3] == [
        "Anonymous track #7 entered Restricted.", "Anonymous track #7 remained in Restricted beyond the 4.0 s threshold."]
    assert report["summary"]["provenance"] == "template_fallback"
    assert {e["frame_number"] for e in report["evidence"]} >= {20, 40, 51}
    for item in report["evidence"]:  #Every evidence frame exists and is served redacted
        assert api.get(f"/api/runs/{run_id}/frames/{item['frame_number']}",
                       params={"annotated": "true", "track_id": 7}).status_code == 200
    assert api.get(f"/api/sessions/{sid}/status").json()["status"] == "completed"
    md = api.get(f"/api/incidents/{incident.incident_id}/report", params={"format": "markdown"})
    assert md.headers["content-type"].startswith("text/markdown")
    assert md.headers["content-disposition"] == f'attachment; filename="incident-{incident.incident_id}.md"'
    assert "Priority reflects configured site rules. It does not indicate intent." in md.text
    assert "Review priority: Medium" in md.text


def test_p14_report_references_only_existing_events_and_frames(api, db_session, clip_bytes):
    from src.resources.db.models import EventRecord, FrameRecord  # pylint: disable=import-outside-toplevel
    _, run_id = analyze(api, db_session, clip_bytes)
    incident = incident_of(db_session, run_id)
    investigate_incident(db_session, incident.incident_id, None)
    report = api.get(f"/api/incidents/{incident.incident_id}/report").json()
    events = {e.event_id: e for e in db_session.execute(select(EventRecord).where(EventRecord.run_id == run_id)).scalars()}
    frames = {f.frame_number: f.video_timestamp_seconds for f in db_session.execute(
        select(FrameRecord).where(FrameRecord.run_id == run_id)).scalars()}
    for entry in report["timeline"]:  #INV-10: every timestamp belongs to an event of the same run
        assert entry["event_id"] in events
        assert events[entry["event_id"]].video_timestamp_seconds == entry["video_timestamp_seconds"]
    for item in report["evidence"]:  #INV-9: every evidence frame is a sampled frame of the run
        assert item["run_id"] == run_id and item["frame_number"] in frames
        assert frames[item["frame_number"]] == pytest.approx(item["video_timestamp_seconds"])
    assert set(incident.event_ids) <= set(events)  #INV-8


def test_investigation_is_not_repeated(api, db_session, clip_bytes):
    _, run_id = analyze(api, db_session, clip_bytes)
    incident = incident_of(db_session, run_id)
    investigate_incident(db_session, incident.incident_id, None)
    first = db_session.execute(select(AgentFindingRecord.finding_id)).scalars().all()
    investigate_incident(db_session, incident.incident_id, None)
    again = db_session.execute(select(AgentFindingRecord.finding_id)).scalars().all()
    assert sorted(first) == sorted(again)


def test_valid_model_text_is_used_and_a_model_cannot_change_the_priority(api, db_session, clip_bytes):
    _, run_id = analyze(api, db_session, clip_bytes)
    incident = incident_of(db_session, run_id)
    stub = StubClient([
        {"interpretation": "Anonymous track #7 entered Restricted at 00:04.0 and left at 00:10.2.",
         "basis_event_ids": []},  #No event IDs: rejected, so the template is used for this step
        {"interpretation": "Anonymous track #7 entered Restricted at 00:04.0 and left at 00:10.2.",
         "basis_event_ids": []},
        {"basis": "Review priority high under P-1 for anonymous track #7."},  #Wrong priority in text only
        {"summary": "Anonymous track #7 remained in Restricted for 6.2 s, beyond the 4.0 s threshold."},
    ])
    investigate_incident(db_session, incident.incident_id, stub)
    db_session.refresh(incident)
    assert incident.review_priority == "medium"  #Priority comes from the policy, never from model text
    findings = {f.agent_name: f.body for f in db_session.execute(select(AgentFindingRecord)).scalars()}
    assert findings["behavior_analysis"]["generation"]["fallback_reason"] == "llm_error"
    assert findings["safety_risk_assessment"]["output"]["review_priority"] == "medium"
    assert findings["safety_risk_assessment"]["generation"]["method"] == "llm"
    assert incident.summary_provenance == "llm" and incident.summary.startswith("Anonymous track #7 remained")


def test_s6_failed_agent_gives_analysis_incomplete_and_the_rest_still_run(api, db_session, clip_bytes, monkeypatch):
    _, run_id = analyze(api, db_session, clip_bytes)
    incident = incident_of(db_session, run_id)
    original = behavior.run

    def failing(context, llm=None):
        finding = original(context, llm)
        return finding.model_copy(update={"status": AgentStatus.FAILED, "error": "pattern_mismatch", "interpretations": []})

    monkeypatch.setattr(behavior, "run", failing)
    assert investigate_incident(db_session, incident.incident_id, None) == "analysis_incomplete"
    statuses = {f.agent_name: f.status for f in db_session.execute(select(AgentFindingRecord)).scalars()}
    assert statuses == {"vision_analysis": "completed", "behavior_analysis": "failed",
                        "safety_risk_assessment": "completed", "incident_investigator": "completed"}
    assert db_session.get(AnalysisRunRecord, run_id).status == "completed_with_errors"
    assert api.get(f"/api/incidents/{incident.incident_id}/report").status_code == 200
    review = api.post(f"/api/incidents/{incident.incident_id}/review",
                      json={"action": "acknowledge", "reviewer_name": "Demo operator"})
    assert review.status_code == 201  #An incomplete incident can still be reviewed


def test_determinism_two_runs_give_identical_events_incidents_and_priorities(api, db_session, clip_bytes):
    def snapshot(run_id):
        events = api.get(f"/api/sessions/{db_session.get(AnalysisRunRecord, run_id).session_id}/events").json()["items"]
        incident = incident_of(db_session, run_id)
        return ([(e["sequence"], e["event_type"], e["video_timestamp_seconds"], e["track_id"], e["attributes"].get("dwell_seconds"))
                 for e in events], (incident.title, incident.review_priority, incident.start_seconds, incident.end_seconds))
    first = analyze(api, db_session, clip_bytes)[1]
    second = analyze(api, db_session, clip_bytes)[1]
    assert snapshot(first) == snapshot(second)


"""REVIEWS-----------------------------------------------------------"""
def ready_incident(api, db_session, clip_bytes):
    _, run_id = analyze(api, db_session, clip_bytes)
    incident = incident_of(db_session, run_id)
    return incident.incident_id, run_id


def review(api, incident_id, **body):
    return api.post(f"/api/incidents/{incident_id}/review", json={"reviewer_name": "Demo operator", **body})


def test_review_before_analysis_is_refused(api, db_session, clip_bytes):
    incident_id, _ = ready_incident(api, db_session, clip_bytes)
    response = review(api, incident_id, action="acknowledge")
    assert response.status_code == 409 and response.json()["type"].endswith("/incident-not-reviewable")


def test_review_flow_is_append_only_with_transitions(api, db_session, clip_bytes):
    incident_id, _ = ready_incident(api, db_session, clip_bytes)
    investigate_incident(db_session, incident_id, None)
    note = review(api, incident_id, action="annotate", note="Checked the footage.")
    assert note.status_code == 201 and note.json()["incident_status"] == "awaiting_human_review"
    dismissed = review(api, incident_id, action="dismiss", dismiss_reason="authorized_activity", note="Scheduled work.")
    assert dismissed.json()["incident_status"] == "dismissed"
    assert review(api, incident_id, action="acknowledge").json()["incident_status"] == "acknowledged"
    detail = api.get(f"/api/incidents/{incident_id}").json()
    assert [r["action"] for r in detail["reviews"]] == ["annotate", "dismiss", "acknowledge"]
    assert detail["incident"]["status"] == "acknowledged"
    report = api.get(f"/api/incidents/{incident_id}/report").json()
    assert [r["action"] for r in report["human_review"]] == ["annotate", "dismiss", "acknowledge"]
    md = api.get(f"/api/incidents/{incident_id}/report", params={"format": "markdown"}).text
    assert "Demo operator: dismiss; reason: authorized_activity; note: Scheduled work." in md


def test_review_validation_rules(api, db_session, clip_bytes):
    incident_id, _ = ready_incident(api, db_session, clip_bytes)
    investigate_incident(db_session, incident_id, None)
    assert review(api, incident_id, action="dismiss").status_code == 422
    assert review(api, incident_id, action="acknowledge", dismiss_reason="other").status_code == 422
    assert review(api, incident_id, action="annotate").status_code == 422
    assert review(api, incident_id, action="explode").status_code == 422
    assert review(api, "inc_" + "0" * 26, action="acknowledge").status_code == 404
    assert api.get(f"/api/incidents/{incident_id}").json()["reviews"] == []  #Nothing was recorded


def test_report_404_before_analysis_and_cascade_delete(api, db_session, clip_bytes):
    sid, run_id = analyze(api, db_session, clip_bytes)
    incident = incident_of(db_session, run_id)
    assert api.get(f"/api/incidents/{incident.incident_id}/report").status_code == 404
    investigate_incident(db_session, incident.incident_id, None)
    review(api, incident.incident_id, action="acknowledge")
    assert api.delete(f"/api/sessions/{sid}").status_code == 204
    for model in (IncidentRecord, AgentFindingRecord, ReportRecord):
        assert db_session.execute(select(model)).scalars().all() == []
