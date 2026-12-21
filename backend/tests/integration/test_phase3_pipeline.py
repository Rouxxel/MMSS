"""
#############################################################################
### Phase 3 pipeline and API tests
###
### @file test_phase3_pipeline.py
### @author Sebastian Russo
### @date 2026
#############################################################################

Scenario S-1 end to end with a scripted detector: detections, tracks, events and one
open incident are stored, and the read endpoints return them. Also checks that a frame
dropped by redaction leaves no detections, and the real ByteTrack on scripted boxes.
"""

#Native imports
from contextlib import contextmanager

#Third-party imports
import cv2
import numpy as np
import pytest
from sqlalchemy import func, select

#Other files imports
from src.models.enums import ObjectGroup
from src.models.system import DetectorInfo
from src.perception.bank import DetectorBank
from src.perception.fake import FakeDetector, PassthroughTracker
from src.perception.tracking import ByteTrackAdapter
from src.pipeline.run_analysis import run_analysis
from src.redaction import factory as redaction_factory
from src.redaction.redactor import FakeRedactor
from src.resources.db.models import DetectionRecord, EventRecord, IncidentRecord, TrackRecord
from src.services import detectors_service
from tests.conftest import prepare_uploaded_video

W, H, FPS = 160, 120, 5
ZONE = {
    "name": "Restricted", "polygon": [[0.5, 0.2], [0.95, 0.2], [0.95, 0.95], [0.5, 0.95]],
    "rules": {"alert_on_entry": False, "dwell_threshold_seconds": 4.0},
}
OUTSIDE_BOX = [10, 20, 40, 100]    #Anchor (25, 100) -> x=0.16: outside the zone
INSIDE_BOX = [100, 20, 130, 100]   #Anchor (115, 100) -> x=0.72, y=0.83: inside


@pytest.fixture(scope="session")
def clip_bytes(tmp_path_factory) -> bytes:
    """20 s, 5 fps, 160x120 video (100 frames)."""
    path = tmp_path_factory.mktemp("clip") / "c.mp4"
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


def person_script(first_inside: int, last_inside: int, total=100):
    """Person outside until `first_inside`, inside through `last_inside`, outside again, then gone at the end."""
    frames = {}
    for n in range(total):
        box = INSIDE_BOX if first_inside <= n <= last_inside else OUTSIDE_BOX
        frames[n] = [{"track_id": 7, "box": box, "confidence": 0.9}]
    return {"frames": frames}


def start_run(api, clip, sampling_fps=5):
    sid = api.post("/api/sessions", json={"name": "S", "camera_id": "SIM-CAM-01"}).json()["session_id"]
    api.post(f"/api/sessions/{sid}/video", files={"file": ("a.mp4", clip, "video/mp4")})
    prepare_uploaded_video(sid)
    api.put(f"/api/sessions/{sid}/zones", json={"zones": [ZONE]})
    run_id = api.post(f"/api/sessions/{sid}/analyze", json={"sampling_fps": sampling_fps}).json()["run_id"]
    return sid, run_id


def job_id(db_session, run_id):
    from src.resources.db.models import JobRecord  # pylint: disable=import-outside-toplevel
    return db_session.execute(select(JobRecord.job_id).where(JobRecord.run_id == run_id)).scalar_one()


def execute(db_session, run_id, script, redactor=None, tracker=PassthroughTracker):
    bank = DetectorBank([FakeDetector(script)])
    return run_analysis(shared(db_session), run_id, job_id(db_session, run_id), redactor or FakeRedactor(),
                        bank, lambda cfg: tracker())


def test_s1_zone_demo_reaches_an_open_incident(api, db_session, clip_bytes):
    sid, run_id = start_run(api, clip_bytes)
    #Person walks in at frame 20 (4.0 s), stays 30 frames (6 s), leaves at frame 51 (10.2 s)
    assert execute(db_session, run_id, person_script(20, 50)) == "completed"

    events = api.get(f"/api/sessions/{sid}/events").json()
    kinds = [(e["sequence"], e["event_type"], e["video_timestamp_seconds"]) for e in events["items"]]
    assert kinds == [
        (1, "track_started", 0.0), (2, "zone_entry", 4.0), (3, "zone_dwell_threshold_exceeded", 8.0),
        (4, "zone_exit", 10.2), (5, "track_ended", 19.8),
    ]
    assert events["last_sequence"] == 5 and events["run_status"] == "investigating"  #Agents have not run yet
    dwell = events["items"][2]
    assert dwell["attributes"]["dwell_seconds"] == 4.0 and dwell["attributes"]["entry_event_id"] == events["items"][1]["event_id"]
    assert api.get(f"/api/sessions/{sid}/events", params={"after_sequence": 3}).json()["items"][0]["sequence"] == 4
    assert api.get(f"/api/sessions/{sid}/events", params={"event_type": "zone_exit"}).json()["items"][0]["sequence"] == 4
    assert api.get(f"/api/sessions/{sid}/events", params={"track_id": 99}).json()["items"] == []

    incidents = api.get(f"/api/sessions/{sid}/incidents").json()["items"]
    assert len(incidents) == 1
    incident = incidents[0]
    assert incident["title"] == "Prolonged presence in configured zone: Restricted"
    assert incident["status"] == "pending_analysis" and incident["review_priority"] == "medium"
    assert incident["short_explanation"].startswith("Anonymous track #7 remained in Restricted for 6 s")
    detail = api.get(f"/api/incidents/{incident['incident_id']}").json()
    assert [e["event_type"] for e in detail["events"]] == ["zone_entry", "zone_dwell_threshold_exceeded", "zone_exit"]
    assert detail["incident"]["rules_triggered"][0]["rule_id"] == "prolonged_presence"
    assert detail["incident"]["start_seconds"] == 4.0 and detail["incident"]["end_seconds"] == 10.2
    assert api.get("/api/incidents", params={"session_id": sid}).json()["items"][0]["incident_id"] == incident["incident_id"]
    assert api.get("/api/incidents", params={"priority": "high", "session_id": sid}).json()["items"] == []

    #Detections window: every analyzed frame is listed, with the tracked box
    window = api.get(f"/api/sessions/{sid}/detections", params={"from_seconds": 3.9, "to_seconds": 4.3}).json()
    assert [f["frame_number"] for f in window["frames"]] == [20, 21]
    assert window["frames"][0]["detections"][0]["track_id"] == 7 and window["video"] == {"width": W, "height": H}
    assert api.get(f"/api/sessions/{sid}/detections", params={"from_seconds": 0, "to_seconds": 61}).status_code == 422
    empty = api.get(f"/api/sessions/{sid}/detections", params={"from_seconds": 100, "to_seconds": 110}).json()
    assert empty["frames"] == []

    status = api.get(f"/api/sessions/{sid}/status").json()
    assert status["counts"] == {"detections": 100, "events": 5, "incidents": 1}
    track = db_session.execute(select(TrackRecord)).scalars().one()
    assert (track.track_id, track.observed_frames, track.first_seen_seconds, track.last_seen_seconds) == (7, 100, 0.0, 19.8)
    assert api.get("/api/stats").json()["events"] >= 5


def test_short_stay_has_no_incident(api, db_session, clip_bytes):
    sid, run_id = start_run(api, clip_bytes)
    execute(db_session, run_id, person_script(20, 25))  #1.2 s inside, threshold 4 s
    kinds = [e["event_type"] for e in api.get(f"/api/sessions/{sid}/events").json()["items"]]
    assert "zone_dwell_threshold_exceeded" not in kinds and "zone_exit" in kinds
    assert api.get(f"/api/sessions/{sid}/incidents").json()["items"] == []


def test_stay_open_at_video_end_closes_with_video_end(api, db_session, clip_bytes):
    sid, run_id = start_run(api, clip_bytes)
    execute(db_session, run_id, person_script(40, 99))
    exit_ = next(e for e in api.get(f"/api/sessions/{sid}/events").json()["items"] if e["event_type"] == "zone_exit")
    assert exit_["attributes"]["reason"] == "video_end" and exit_["video_timestamp_seconds"] == 19.8
    assert api.get(f"/api/sessions/{sid}/incidents").json()["items"][0]["status"] == "pending_analysis"


def test_dropped_frame_leaves_no_detections_or_events(api, db_session, clip_bytes):
    sid, run_id = start_run(api, clip_bytes)
    execute(db_session, run_id, person_script(20, 50), redactor=FakeRedactor(fail_on=lambda n: n == 21))
    frames = set(db_session.execute(select(DetectionRecord.frame_number).where(DetectionRecord.run_id == run_id)).scalars())
    assert 21 not in frames and len(frames) == 99
    status = api.get(f"/api/sessions/{sid}/status").json()
    assert status["progress"]["frames_failed"] == 1 and status["redaction"]["frames_dropped"] == 1


def test_detector_below_threshold_is_ignored(api, db_session, clip_bytes):
    sid, run_id = start_run(api, clip_bytes)
    script = {"frames": {n: [{"track_id": 1, "box": INSIDE_BOX, "confidence": 0.2}] for n in range(100)}}
    execute(db_session, run_id, script)  #Default confidence threshold 0.4
    assert db_session.execute(select(func.count()).select_from(DetectionRecord)).scalar_one() == 0
    assert db_session.execute(select(func.count()).select_from(EventRecord)).scalar_one() == 0


def test_real_bytetrack_gives_stable_anonymous_ids(api, db_session, clip_bytes):
    """Two people moving slowly with the real tracker: two sequential IDs, nothing linked to an identity."""
    sid, run_id = start_run(api, clip_bytes)
    frames = {n: [{"box": [10 + n, 20, 40 + n, 100], "confidence": 0.9},
                  {"box": [100, 20, 130, 100 - (n % 3)], "confidence": 0.9}] for n in range(100)}
    execute(db_session, run_id, {"frames": frames}, tracker=lambda: ByteTrackAdapter(5.0, 0.4, 2.0))
    ids = set(db_session.execute(select(DetectionRecord.track_id).where(
        DetectionRecord.run_id == run_id, DetectionRecord.track_id.is_not(None))).scalars())
    assert ids == {1, 2}


def test_annotated_frame_draws_box_and_zone_on_the_redacted_frame(api, db_session, clip_bytes):
    sid, run_id = start_run(api, clip_bytes)
    execute(db_session, run_id, person_script(20, 50))
    plain = api.get(f"/api/runs/{run_id}/frames/25")
    annotated = api.get(f"/api/runs/{run_id}/frames/25", params={"annotated": "true", "track_id": 7})
    assert annotated.status_code == 200 and annotated.content != plain.content
    again = api.get(f"/api/runs/{run_id}/frames/25", params={"annotated": "true", "track_id": 7})
    assert again.content == annotated.content  #Cached
    image = cv2.imdecode(np.frombuffer(annotated.content, np.uint8), cv2.IMREAD_COLOR)
    assert image.shape[:2] == (H, W)
    assert api.get(f"/api/runs/{run_id}/frames/9999", params={"annotated": "true"}).status_code == 404


def test_detectors_endpoint_reports_availability(api, monkeypatch):
    monkeypatch.undo()
    names = {d["name"]: d for d in api.get("/api/detectors").json()["items"]}
    assert "general" in names and isinstance(names["general"]["available"], bool)
