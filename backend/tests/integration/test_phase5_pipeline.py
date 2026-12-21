"""
#############################################################################
### Phase 5 pipeline tests
###
### @file test_phase5_pipeline.py
### @author Sebastian Russo
### @date 2026
#############################################################################

Scripted multi-group detections (no model weights needed): animal, weapon-like candidate near a
person box, smoke, and hazard labels with and without a host object. Each case goes from a
pipeline run to an incident, its agents and its report. Real specialist adapters are reported
as unavailable.
"""

#Native imports
from contextlib import contextmanager

#Third-party imports
import cv2
import numpy as np
import pytest
from sqlalchemy import select

from src.models.enums import ObjectGroup
from src.models.system import DetectorInfo
from src.orchestration.orchestrator import investigate_incident
from src.perception.bank import DetectorBank
from src.perception.fake import FakeDetector, PassthroughTracker
from src.pipeline.run_analysis import run_analysis
from src.redaction import factory as redaction_factory
from src.redaction.redactor import FakeRedactor
from src.resources.db.models import IncidentRecord, JobRecord
from src.services import detectors_service
from tests.conftest import prepare_uploaded_video

W, H, FPS = 160, 120, 5
ZONE = {"name": "Restricted", "polygon": [[0.5, 0.2], [0.95, 0.2], [0.95, 0.95], [0.5, 0.95]],
        "rules": {"alert_on_entry": False, "dwell_threshold_seconds": 4.0}}
PERSON_FAR = [10, 20, 40, 100]


@pytest.fixture(scope="session")
def clip_bytes(tmp_path_factory) -> bytes:
    path = tmp_path_factory.mktemp("clip5") / "c.mp4"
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


def frames(spec):
    """spec: {frame_number: [entries]} for a range described by (start, stop, entry) triples."""
    out = {}
    for start, stop, entry in spec:
        for n in range(start, stop):
            out.setdefault(n, []).append(entry)
    return {"frames": out}


def analyze(api, db_session, clip, detectors):
    sid = api.post("/api/sessions", json={"name": "Warehouse", "camera_id": "SIM-CAM-01"}).json()["session_id"]
    api.post(f"/api/sessions/{sid}/video", files={"file": ("a.mp4", clip, "video/mp4")})
    prepare_uploaded_video(sid, db_session)
    api.put(f"/api/sessions/{sid}/zones", json={"zones": [ZONE]})
    run_id = api.post(f"/api/sessions/{sid}/analyze", json={"sampling_fps": 5}).json()["run_id"]
    job_id = db_session.execute(select(JobRecord.job_id).where(JobRecord.run_id == run_id,
                                                              JobRecord.type == "analyze_run")).scalar_one()
    run_analysis(shared(db_session), run_id, job_id, FakeRedactor(), DetectorBank(detectors),
                 lambda cfg: PassthroughTracker())
    return sid, run_id


def incidents(db_session, run_id):
    return db_session.execute(select(IncidentRecord).where(IncidentRecord.run_id == run_id)
                              .order_by(IncidentRecord.start_seconds)).scalars().all()


def report_text(api, incident_id) -> str:
    report = api.get(f"/api/incidents/{incident_id}/report").json()
    md = api.get(f"/api/incidents/{incident_id}/report", params={"format": "markdown"}).text
    return report["summary"]["text"] + "\n" + md


def test_s11_dog_gives_one_low_priority_animal_incident_and_a_report(api, db_session, clip_bytes):
    dog = {"group": "animal", "class": "dog", "track_id": 3, "box": [100, 60, 140, 100], "confidence": 0.8}
    general = FakeDetector(frames([(10, 40, dog)]), groups=[ObjectGroup.ANIMAL])
    sid, run_id = analyze(api, db_session, clip_bytes, [general])
    (incident,) = incidents(db_session, run_id)
    assert incident.title == "Animal detected: dog" and incident.review_priority == "low"
    assert incident.rule_id == "animal_presence" and incident.track_id == 3 and incident.status == "pending_analysis"
    events = [e["event_type"] for e in api.get(f"/api/sessions/{sid}/events").json()["items"]]
    assert "candidate_detected" in events and "candidate_cleared" in events
    assert investigate_incident(db_session, incident.incident_id, None) == "awaiting_human_review"
    detail = api.get(f"/api/incidents/{incident.incident_id}").json()
    assert [f["status"] for f in detail["findings"]] == ["completed"] * 4
    assert detail["incident"]["uncertainties"][-1].startswith("The automated class label may be wrong")
    assert detail["incident"]["evidence_frames"] and detail["incident"]["priority_provisional"] is False
    text = report_text(api, incident.incident_id)
    assert "An animal (dog) (anonymous track #3) was detected" in text or "Animal detected: dog" in text


def test_s13_single_noisy_frames_make_no_incident(api, db_session, clip_bytes):
    knife = {"group": "bladed_candidate", "class": "knife", "track_id": 4, "box": [100, 60, 120, 80], "confidence": 0.8}
    general = FakeDetector({"frames": {n: [knife] for n in range(0, 100, 5)}}, groups=[ObjectGroup.BLADED_CANDIDATE])
    _, run_id = analyze(api, db_session, clip_bytes, [general])
    assert incidents(db_session, run_id) == []


def test_weapon_like_candidate_near_a_person_is_medium_and_worded_as_an_object(api, db_session, clip_bytes):
    person = {"group": "person", "class": "person", "track_id": 7, "box": [90, 20, 140, 110], "confidence": 0.9}
    knife = {"group": "bladed_candidate", "class": "knife", "track_id": 9, "box": [120, 60, 150, 80], "confidence": 0.8}
    general = FakeDetector(frames([(10, 50, person), (15, 40, knife)]),
                           groups=[ObjectGroup.PERSON, ObjectGroup.BLADED_CANDIDATE])
    sid, run_id = analyze(api, db_session, clip_bytes, [general])
    weapon = [i for i in incidents(db_session, run_id) if i.rule_id == "weapon_candidate"]
    assert len(weapon) == 1
    incident = weapon[0]
    assert incident.title == "Possible bladed object"
    assert (incident.review_priority, incident.rules_triggered[0]["object_group"]) == ("medium", "bladed_candidate")
    detected = next(e for e in api.get(f"/api/sessions/{sid}/events", params={"event_type": "candidate_detected"}).json()["items"])
    assert detected["attributes"]["overlaps_track_id"] == 7 and detected["object_type"] == "bladed_candidate"
    window = api.get(f"/api/sessions/{sid}/detections", params={"from_seconds": 4, "to_seconds": 5}).json()
    knife_items = [d for f in window["frames"] for d in f["detections"] if d["class_name"] == "knife"]
    assert knife_items and knife_items[0]["overlaps_track_id"] == 7
    assert investigate_incident(db_session, incident.incident_id, None) == "awaiting_human_review"
    text = report_text(api, incident.incident_id).lower()
    assert "possible bladed object" in text and "overlapping the box of anonymous track #7" in text
    assert "automated detection of this object class is unreliable" in text
    for banned in ("armed", "holding", "carrying", "held by", "carried by", "weapon-wielding"):
        assert banned not in text


def test_s16_smoke_region_for_five_seconds_is_medium(api, db_session, clip_bytes):
    smoke = {"group": "smoke", "class": "smoke", "box": [20, 20, 80, 70], "confidence": 0.7}
    hazards = FakeDetector(frames([(10, 40, smoke)]), name="hazards", groups=[ObjectGroup.SMOKE], every_n_frames=1)
    general = FakeDetector({"frames": {}}, groups=[ObjectGroup.PERSON])
    _, run_id = analyze(api, db_session, clip_bytes, [general, hazards])
    (incident,) = incidents(db_session, run_id)
    assert incident.title == "Smoke-like region" and incident.rule_id == "fire_or_smoke"
    assert incident.review_priority == "medium" and incident.track_id is None
    assert investigate_incident(db_session, incident.incident_id, None) == "awaiting_human_review"
    assert "smoke-like region" in report_text(api, incident.incident_id).lower()


def test_s17_radioactive_label_on_a_drum_and_s18_label_without_host(api, db_session, clip_bytes):
    drum = {"group": "hazard_host", "class": "drum", "box": [20, 20, 90, 100], "confidence": 0.77}
    on_drum = {"group": "hazard_label", "class": "radioactive", "box": [40, 30, 60, 50], "confidence": 0.81}
    alone = {"group": "hazard_label", "class": "flammable", "box": [120, 30, 140, 50], "confidence": 0.8}
    signs = FakeDetector(frames([(0, 100, drum), (0, 100, on_drum), (0, 100, alone)]), name="signs",
                         groups=[ObjectGroup.HAZARD_LABEL, ObjectGroup.HAZARD_HOST], every_n_frames=1)
    general = FakeDetector({"frames": {}}, groups=[ObjectGroup.PERSON])
    sid, run_id = analyze(api, db_session, clip_bytes, [general, signs])
    by_title = {i.title: i for i in incidents(db_session, run_id)}
    assert set(by_title) == {"Hazard label: radioactive on drum", "Hazard label: flammable"}
    assert (by_title["Hazard label: radioactive on drum"].review_priority) == "medium"  #P-9
    assert (by_title["Hazard label: flammable"].review_priority) == "low"  #P-10
    window = api.get(f"/api/sessions/{sid}/detections", params={"from_seconds": 1, "to_seconds": 1.3}).json()
    items = {d["class_name"]: d for f in window["frames"] for d in f["detections"]}
    assert items["radioactive"]["attached_to"]["class_name"] == "drum"
    assert items["radioactive"]["attached_to"]["bounding_box"] == {"x1": 20.0, "y1": 20.0, "x2": 90.0, "y2": 100.0}
    assert items["flammable"]["attached_to"] is None  #Not inside any host box
    for incident in by_title.values():
        assert investigate_incident(db_session, incident.incident_id, None) == "awaiting_human_review"


def test_unavailable_specialist_adapters_are_reported_with_a_reason(api, monkeypatch):
    monkeypatch.undo()  #Use the real bank configuration
    items = {d["name"]: d for d in api.get("/api/detectors").json()["items"]}
    assert {"general", "weapons", "hazards", "signs"} <= set(items)
    for name in ("weapons", "hazards", "signs"):
        assert items[name]["available"] is False and items[name]["reason"] == "weights not installed"
    assert items["weapons"]["groups"] == ["firearm_candidate", "bladed_candidate", "blunt_candidate"]
    assert items["signs"]["every_n_frames"] == 25
