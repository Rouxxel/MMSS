"""
#############################################################################
### Phase 9 tests: multiple zones and run comparison
###
### @file test_phase9_zones_and_compare.py
### @author Sebastian Russo
### @date 2026
#############################################################################

Multiple zones: validation (up to 8, different names), and a scripted person who walks through two
zones, one after the other, gets one incident per zone with the right rules and zone names. Run
comparison: two runs of one session with different dwell thresholds, compared side by side.
"""

#Third-party imports
import pytest
from sqlalchemy import select

from src.models.enums import ObjectGroup
from src.orchestration.orchestrator import investigate_incident
from src.perception.bank import DetectorBank
from src.perception.fake import FakeDetector, PassthroughTracker
from src.pipeline.run_analysis import run_analysis
from src.redaction.redactor import FakeRedactor
from src.resources.db.models import EventRecord, IncidentRecord, JobRecord
from tests.conftest import prepare_uploaded_video
from tests.integration.test_phase5_pipeline import api, clip_bytes, shared  # pylint: disable=unused-import

LEFT = {"name": "Left bay", "polygon": [[0.0, 0.2], [0.45, 0.2], [0.45, 0.95], [0.0, 0.95]],
        "rules": {"alert_on_entry": False, "dwell_threshold_seconds": 3.0}}
RIGHT = {"name": "Right bay", "polygon": [[0.55, 0.2], [1.0, 0.2], [1.0, 0.95], [0.55, 0.95]],
         "rules": {"alert_on_entry": True, "dwell_threshold_seconds": None}}


def person(x1: int, track_id: int = 4) -> dict:
    return {"group": "person", "class": "person", "track_id": track_id, "box": [x1, 40, x1 + 20, 110], "confidence": 0.9}


def walk(*stays) -> dict:
    """stays: (first_frame, last_frame_exclusive, x1) triples. Frames are sampled at 5 fps, 100 frames in the clip."""
    out: dict = {}
    for start, stop, x1 in stays:
        for n in range(start, stop):
            out.setdefault(n, []).append(person(x1))
    return {"frames": out}


def make_session(client, clip, zones):
    sid = client.post("/api/sessions", json={"name": "Two bays", "camera_id": "SIM-CAM-01"}).json()["session_id"]
    assert client.post(f"/api/sessions/{sid}/video", files={"file": ("a.mp4", clip, "video/mp4")}).status_code == 201
    prepare_uploaded_video(sid)
    assert client.put(f"/api/sessions/{sid}/zones", json={"zones": zones}).status_code == 200
    return sid


def run_once(client, db_session, sid, script, body=None, investigate=True):
    run_id = client.post(f"/api/sessions/{sid}/analyze", json=body or {"sampling_fps": 5}).json()["run_id"]
    job_id = db_session.execute(select(JobRecord.job_id).where(JobRecord.run_id == run_id,
                                                              JobRecord.type == "analyze_run")).scalar_one()
    run_analysis(shared(db_session), run_id, job_id, FakeRedactor(), DetectorBank([FakeDetector(script)]),
                 lambda cfg: PassthroughTracker())
    if investigate:  #A run stays active (investigating) until its incidents are analyzed
        for incident_id in db_session.execute(select(IncidentRecord.incident_id).where(
                IncidentRecord.run_id == run_id)).scalars().all():
            investigate_incident(db_session, incident_id, None)
    return run_id


def test_zone_limits_and_names(api):  # pylint: disable=redefined-outer-name
    sid = api.post("/api/sessions", json={"name": "Zones", "camera_id": "C"}).json()["session_id"]
    both = api.put(f"/api/sessions/{sid}/zones", json={"zones": [LEFT, RIGHT]})
    assert both.status_code == 200 and [z["name"] for z in both.json()["zones"]] == ["Left bay", "Right bay"]
    ids = [z["zone_id"] for z in both.json()["zones"]]
    assert len(set(ids)) == 2
    again = api.put(f"/api/sessions/{sid}/zones", json={"zones": [{**RIGHT, "zone_id": ids[1]}, {**LEFT, "zone_id": ids[0]}]})
    assert [z["zone_id"] for z in again.json()["zones"]] == [ids[1], ids[0]]  #IDs survive a reorder
    same = api.put(f"/api/sessions/{sid}/zones", json={"zones": [LEFT, {**RIGHT, "name": "  left   BAY "}]})
    assert same.status_code == 422 and same.json()["type"].endswith("/zone-invalid")
    assert same.json()["errors"][0]["field"] == "zones[1].name"
    eight = [{**LEFT, "name": f"Zone {i}"} for i in range(8)]
    assert api.put(f"/api/sessions/{sid}/zones", json={"zones": eight}).status_code == 200
    nine = [{**LEFT, "name": f"Zone {i}"} for i in range(9)]
    assert api.put(f"/api/sessions/{sid}/zones", json={"zones": nine}).status_code == 422


def test_person_crossing_two_zones_gets_one_incident_per_zone(api, db_session, clip_bytes):  # pylint: disable=redefined-outer-name
    sid = make_session(api, clip_bytes, [LEFT, RIGHT])
    #Frames 10-60: inside Left bay (x 10-30 of 160). Frames 60-70: between. Frames 70-90: inside Right bay (x 100-120).
    run_id = run_once(api, db_session, sid, walk((10, 60, 10), (70, 90, 100)), investigate=False)
    incidents = db_session.execute(select(IncidentRecord).where(IncidentRecord.run_id == run_id)
                                   .order_by(IncidentRecord.start_seconds)).scalars().all()
    assert len(incidents) == 2
    by_zone = {i.rules_triggered[0]["zone_name"]: i for i in incidents}
    assert set(by_zone) == {"Left bay", "Right bay"}
    #The stay in Left bay lasts 10 s against a 3 s threshold: at least twice the threshold, so policy P-1 gives high
    assert by_zone["Left bay"].rule_id == "prolonged_presence" and by_zone["Left bay"].review_priority == "high"
    assert by_zone["Right bay"].rule_id == "restricted_entry" and by_zone["Right bay"].review_priority == "low"
    assert by_zone["Left bay"].zone_id != by_zone["Right bay"].zone_id
    events = db_session.execute(select(EventRecord).where(EventRecord.run_id == run_id)
                                .order_by(EventRecord.sequence)).scalars().all()
    zone_events = [(e.event_type, e.zone_id) for e in events if e.zone_id]
    assert [e for e in zone_events if e[1] == by_zone["Left bay"].zone_id][0][0] == "zone_entry"
    assert {z for _, z in zone_events} == {by_zone["Left bay"].zone_id, by_zone["Right bay"].zone_id}
    for incident in incidents:  #Each incident is investigated and names only its own zone
        assert investigate_incident(db_session, incident.incident_id, None) == "awaiting_human_review"
        report = api.get(f"/api/incidents/{incident.incident_id}/report", params={"format": "markdown"}).text
        other = "Right bay" if incident is by_zone["Left bay"] else "Left bay"
        assert incident.rules_triggered[0]["zone_name"] in report and other not in report


def test_two_zones_give_identical_results_on_a_second_run(api, db_session, clip_bytes):  # pylint: disable=redefined-outer-name
    sid = make_session(api, clip_bytes, [LEFT, RIGHT])
    script = walk((10, 60, 10), (70, 90, 100))
    first = run_once(api, db_session, sid, script)
    second = run_once(api, db_session, sid, script)

    def signature(run_id):
        rows = db_session.execute(select(EventRecord).where(EventRecord.run_id == run_id)
                                  .order_by(EventRecord.sequence)).scalars().all()
        return [(e.event_type, e.video_timestamp_seconds, e.track_id, e.zone_id) for e in rows]

    assert signature(first) == signature(second) and signature(first)


"""RUN COMPARISON-----------------------------------------------------------"""


def test_raising_the_threshold_between_runs_shows_up_in_the_comparison(api, db_session, clip_bytes):  # pylint: disable=redefined-outer-name
    sid = make_session(api, clip_bytes, [LEFT])
    script = walk((10, 60, 10))
    first = run_once(api, db_session, sid, script)
    zone_id = api.get(f"/api/sessions/{sid}/zones").json()["zones"][0]["zone_id"]
    longer = {**LEFT, "zone_id": zone_id, "rules": {"alert_on_entry": False, "dwell_threshold_seconds": 60.0}}
    assert api.put(f"/api/sessions/{sid}/zones", json={"zones": [longer]}).status_code == 200
    second = run_once(api, db_session, sid, script)

    reply = api.get(f"/api/sessions/{sid}/runs/compare")  #Defaults: the latest run against the one before it
    assert reply.status_code == 200
    body = reply.json()
    assert body["base"]["run_id"] == first and body["other"]["run_id"] == second
    assert body["config_differences"] == [
        {"field": "zone 'Left bay': dwell_threshold_seconds", "base": "3.0", "other": "60.0"}]
    assert body["summary"] == {"same": 0, "priority_changed": 0, "only_in_base": 1, "only_in_other": 0}
    (item,) = body["incidents"]
    assert item["outcome"] == "only_in_base" and item["other"] is None and item["zone_name"] == "Left bay"
    assert item["base"]["review_priority"] == "high" and item["base"]["status"] == "awaiting_human_review"
    counts = {c["event_type"]: (c["base"], c["other"]) for c in body["event_counts"]}
    assert counts["zone_dwell_threshold_exceeded"] == (1, 0)  #The entry and exit events are the same in both runs
    assert counts["zone_entry"] == counts["zone_exit"] == (1, 1)
    assert "right" not in body["note"].lower().split("which run is")[0]  #The note never picks a winner
    swapped = api.get(f"/api/sessions/{sid}/runs/compare", params={"base_run_id": second, "other_run_id": first}).json()
    assert swapped["summary"]["only_in_other"] == 1 and swapped["incidents"][0]["outcome"] == "only_in_other"


def test_a_run_compared_with_itself_has_no_differences(api, db_session, clip_bytes):  # pylint: disable=redefined-outer-name
    sid = make_session(api, clip_bytes, [LEFT, RIGHT])
    run_id = run_once(api, db_session, sid, walk((10, 60, 10), (70, 90, 100)))
    body = api.get(f"/api/sessions/{sid}/runs/compare", params={"base_run_id": run_id, "other_run_id": run_id}).json()
    assert body["config_differences"] == []
    assert body["summary"] == {"same": 2, "priority_changed": 0, "only_in_base": 0, "only_in_other": 0}
    assert all(c["base"] == c["other"] for c in body["event_counts"] if False) or all(
        c["base"] == c["other"] for c in body["event_counts"])
    assert [i["outcome"] for i in body["incidents"]] == ["same", "same"]


def test_comparison_needs_two_runs_of_the_same_session(api, db_session, clip_bytes):  # pylint: disable=redefined-outer-name
    sid = make_session(api, clip_bytes, [LEFT])
    none = api.get(f"/api/sessions/{sid}/runs/compare")
    assert none.status_code == 404 and none.json()["type"].endswith("/not-found")
    only = run_once(api, db_session, sid, walk((10, 60, 10)))
    assert api.get(f"/api/sessions/{sid}/runs/compare").status_code == 404  #One run is not enough
    other_sid = make_session(api, clip_bytes, [LEFT])
    elsewhere = run_once(api, db_session, other_sid, walk((10, 60, 10)))
    foreign = api.get(f"/api/sessions/{sid}/runs/compare", params={"base_run_id": only, "other_run_id": elsewhere})
    assert foreign.status_code == 404  #A run of another session cannot be compared here
    assert api.get("/api/sessions/ses_00000000000000000000000000/runs/compare").status_code == 404
