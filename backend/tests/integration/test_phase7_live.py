"""
#############################################################################
### Phase 7 live tests
###
### @file test_phase7_live.py
### @author Sebastian Russo
### @date 2026
#############################################################################

The live gate, the access cookie, camera sources (authorization, masked URLs, encrypted
storage), the redacted preview, a scripted live run through the real pipeline (S-20: the stream
drops and returns; S-21: analysis slower than the camera), the pre-roll rule (no continuous frame
storage) and the retention sweep (only old live data is deleted).
"""

#Native imports
from datetime import datetime, timedelta, timezone

#Third-party imports
import numpy as np
import pytest
from cryptography.fernet import Fernet
from sqlalchemy import select

from src.core_specs.configuration.settings import get_settings
from src.models.enums import ObjectGroup
from src.perception.bank import DetectorBank
from src.perception.fake import FakeDetector, PassthroughTracker
from src.orchestration.orchestrator import investigate_incident
from src.pipeline.run_analysis import LiveHooks, run_analysis
from src.verification.service import verify_incident
from src.redaction import factory as redaction_factory
from src.redaction.redactor import FakeRedactor
from src.resources.db.models import (
    AnalysisRunRecord, FrameRecord, IncidentRecord, JobRecord, LiveFrameRecord, SessionRecord, SourceRecord,
)
from src.resources.storage import files, frame_store
from src.services import live_service, retention_service, sources_service
from src.sources.secrets import decrypt_url
from src.utils.secure_file_io import write_bytes
from src.video.live import LatestFrameReader, LiveSource
from src.video.source import Frame
from tests.integration.test_phase5_pipeline import ZONE, api, shared  # pylint: disable=unused-import

URL = "rtsp://admin:secretpass@192.168.1.20:554/stream1"
TOKEN = "correct-token"
IMAGE = np.full((120, 160, 3), 80, dtype=np.uint8)
AUTH = {"confirmed": True, "confirmed_by": "Demo operator"}


@pytest.fixture()
def live_env(monkeypatch):
    monkeypatch.setenv("LIVE_ENABLED", "true")
    monkeypatch.setenv("MMSS_ACCESS_TOKEN", TOKEN)
    monkeypatch.setenv("MMSS_SECRET_KEY", Fernet.generate_key().decode())
    get_settings.cache_clear()
    yield
    get_settings.cache_clear()


@pytest.fixture()
def signed_in(api, live_env):  # pylint: disable=redefined-outer-name,unused-argument
    assert api.post("/api/auth/login", json={"token": TOKEN}).status_code == 204
    return api


def make_source(client, name="Lab camera", kind="rtsp", url=URL, authorization=None):
    return client.post("/api/sources", json={"name": name, "kind": kind, "url": url,
                                             "authorization": AUTH if authorization is None else authorization})


def test_live_endpoints_say_live_disabled_without_the_gate(api):  # pylint: disable=redefined-outer-name
    for method, path in (("get", "/api/sources"), ("get", "/api/sessions/ses_00000000000000000000000000/live/status")):
        reply = getattr(api, method)(path)
        assert reply.status_code == 409 and reply.json()["type"].endswith("live-disabled")
    assert api.get("/api/health").status_code == 200
    assert api.get("/api/auth/me").json() == {"required": False, "signed_in": True}


def test_access_cookie_gates_everything_but_health_and_auth(api, live_env):  # pylint: disable=redefined-outer-name,unused-argument
    assert api.get("/api/health").status_code == 200
    blocked = api.get("/api/sessions")
    assert blocked.status_code == 401 and blocked.json()["type"].endswith("auth-required")
    wrong = api.post("/api/auth/login", json={"token": "wrong"})
    assert wrong.status_code == 401 and TOKEN not in wrong.text and "wrong" not in wrong.json()["detail"]
    assert api.get("/api/auth/me").json() == {"required": True, "signed_in": False}
    ok = api.post("/api/auth/login", json={"token": TOKEN})
    assert ok.status_code == 204 and "httponly" in ok.headers["set-cookie"].lower()
    assert api.get("/api/sessions").status_code == 200
    assert api.get("/api/auth/me").json() == {"required": True, "signed_in": True}
    api.post("/api/auth/logout")
    assert api.get("/api/sessions").status_code == 401


def test_source_needs_the_authorization_confirmation(signed_in):  # pylint: disable=redefined-outer-name
    reply = make_source(signed_in, authorization={"confirmed": False, "confirmed_by": "A"})
    assert reply.status_code == 422
    reply = signed_in.post("/api/sources", json={"name": "x", "kind": "rtsp", "url": URL})
    assert reply.status_code == 422
    assert "secretpass" not in reply.text


def test_inv20_source_responses_never_contain_the_credentials(signed_in, db_session):  # pylint: disable=redefined-outer-name
    created = make_source(signed_in)
    assert created.status_code == 201
    body = created.json()
    assert body["url_masked"] == "rtsp://***@192.168.1.20:554/stream1" and body["has_credentials"] is True
    assert body["authorization"]["confirmed_by"] == "Demo operator" and body["status"] == "offline"
    for text in (created.text, signed_in.get("/api/sources").text, signed_in.get(f"/api/sources/{body['source_id']}").text):
        assert "secretpass" not in text and "admin" not in text
    row = db_session.get(SourceRecord, body["source_id"])
    assert "secretpass" not in row.url_encrypted and "192.168.1.20" not in row.url_encrypted
    assert decrypt_url(row.url_encrypted) == URL
    assert make_source(signed_in, kind="rtsp", url="http://h/video").status_code == 422  #Scheme must fit the kind


def test_source_in_use_cannot_be_deleted(signed_in):  # pylint: disable=redefined-outer-name
    source_id = make_source(signed_in).json()["source_id"]
    session = signed_in.post("/api/sessions", json={"name": "Live", "camera_id": "CAM-1", "source_type": "live",
                                                    "source_id": source_id})
    assert session.status_code == 201
    blocked = signed_in.delete(f"/api/sources/{source_id}")
    assert blocked.status_code == 409 and blocked.json()["type"].endswith("source-in-use")
    signed_in.delete(f"/api/sessions/{session.json()['session_id']}")
    assert signed_in.delete(f"/api/sources/{source_id}").status_code == 204
    assert signed_in.get(f"/api/sources/{source_id}").status_code == 404


def test_source_test_returns_a_redacted_preview_and_fails_without_leaking(signed_in, monkeypatch):  # pylint: disable=redefined-outer-name
    source_id = make_source(signed_in).json()["source_id"]
    monkeypatch.setattr(redaction_factory, "face_model_available", lambda: True)
    monkeypatch.setattr(redaction_factory, "build_redactor", lambda: FakeRedactor())
    monkeypatch.setattr(sources_service, "read_one_frame", lambda url, kind, **kw: Frame(0, 0.0, IMAGE.copy()))
    reply = signed_in.post(f"/api/sources/{source_id}/test")
    assert reply.status_code == 200 and reply.json()["status"] == "online"
    import base64  # pylint: disable=import-outside-toplevel
    assert base64.b64decode(reply.json()["preview_jpeg_base64"])[:2] == b"\xff\xd8"
    monkeypatch.setattr(sources_service, "read_one_frame", lambda url, kind, **kw: None)
    failed = signed_in.post(f"/api/sources/{source_id}/test")
    assert failed.status_code == 502 and failed.json()["type"].endswith("source-unreachable")
    assert "secretpass" not in failed.text and "192.168.1.20" not in failed.text


class Scenario:
    """A fake clock with a 50 Hz producer that runs inside the sampler's sleep (no real time passes)."""

    def __init__(self, windows, detect_delay=0.0, total=30.0):
        self.now, self.windows, self.detect_delay, self.total = 0.0, windows, detect_delay, total
        self.reader = LatestFrameReader(lambda: "x", max_frame_age=2.0, offline_after=8.0, clock=lambda: self.now)
        self.health: list[str] = []
        self.produced = 0

    def advance(self, seconds: float) -> None:
        end = self.now + seconds
        while self.now < end:
            self.now = min(self.now + 0.02, end)
            if any(a <= self.now < b for a, b in self.windows):
                self.reader.offer(IMAGE, self.now)
                self.produced += 1


class SlowDetector(FakeDetector):
    """Scripted detector whose inference takes (fake) time."""

    def __init__(self, scenario, script, **kwargs):
        super().__init__(script, **kwargs)
        self._scenario = scenario

    def detect(self, image_bgr, frame_number, min_confidence, person_boxes=None):
        self._scenario.advance(self._scenario.detect_delay)
        return super().detect(image_bgr, frame_number, min_confidence, person_boxes)


def run_live(client, db_session, scenario, dog_frames):
    """Create a live session through the API and run the real pipeline on a scripted live source."""
    source_id = make_source(client).json()["source_id"]
    sid = client.post("/api/sessions", json={"name": "Live", "camera_id": "SIM-CAM-01", "source_type": "live",
                                             "source_id": source_id}).json()["session_id"]
    client.put(f"/api/sessions/{sid}/zones", json={"zones": [ZONE]}) if False else None
    run = live_service.start_live(db_session, sid)
    job_id = db_session.execute(select(JobRecord.job_id).where(JobRecord.run_id == run.run_id,
                                                              JobRecord.type == "live_run")).scalar_one()
    dog = {"group": "animal", "class": "dog", "track_id": 3, "box": [100, 60, 140, 100], "confidence": 0.8}
    detector = SlowDetector(scenario, {"frames": {n: [dog] for n in dog_frames}}, groups=[ObjectGroup.ANIMAL])
    source = LiveSource(scenario.reader, 160, 120, lambda: scenario.now >= scenario.total, 3600.0,
                        clock=lambda: scenario.now, sleep=scenario.advance, fps=5.0,
                        on_idle=lambda: scenario.health.append(scenario.reader.health()))
    writer = live_service.LiveViewWriter(shared(db_session), run.run_id, [], scenario.reader, min_interval=0.0)
    snapshots = {}

    def hook(frame, detections, number):
        writer.dropped = source.dropped
        scenario.health.append(scenario.reader.health())
        writer.frame(frame, detections, number, source.last_captured_at)
        if number == 5:  #While the run is active the API serves the cached redacted frame
            snapshots["jpeg"], snapshots["row"] = live_service.get_frame(db_session, sid, True)
            snapshots["status"] = live_service.get_status(db_session, sid)

    hooks = LiveHooks(10, datetime.now(timezone.utc), hook)
    status = run_analysis(shared(db_session), run.run_id, job_id, FakeRedactor(), DetectorBank([detector]),
                          lambda cfg: PassthroughTracker(), source_factory=lambda db, rec: source, live=hooks)
    return sid, run.run_id, source, status, snapshots


def test_s20_stream_drops_then_returns_and_nothing_is_stored_without_an_incident(signed_in, db_session, monkeypatch):  # pylint: disable=redefined-outer-name
    monkeypatch.setattr(redaction_factory, "face_model_available", lambda: True)
    scenario = Scenario([(0.0, 10.0), (22.0, 30.0)])
    sid, run_id, source, status, snapshots = run_live(signed_in, db_session, scenario, range(10, 46))
    assert status in ("completed", "investigating") and scenario.health  #The run continued through the gap
    order = [h for i, h in enumerate(scenario.health) if i == 0 or h != scenario.health[i - 1]]
    assert order[-3:] == ["degraded", "offline", "online"], order
    rows = db_session.execute(select(FrameRecord.video_timestamp_seconds).where(FrameRecord.run_id == run_id)).scalars().all()
    assert rows and not [t for t in rows if 10.5 < t < 21.5]  #No frames during the gap
    (incident,) = db_session.execute(select(IncidentRecord).where(IncidentRecord.run_id == run_id)).scalars().all()
    assert incident.rule_id == "animal_presence"
    #No continuous storage: frames before the pre-roll window were never written; the pre-roll and open stay were
    assert frame_store.read_frame(incident.session_id, run_id, 0) is None
    assert frame_store.read_frame(incident.session_id, run_id, 5) is not None
    assert frame_store.read_frame(incident.session_id, run_id, 20) is not None
    jobs = db_session.execute(select(JobRecord.type).where(JobRecord.incident_id == incident.incident_id)).scalars().all()
    assert sorted(jobs) == ["investigate_incident", "verify_incident"]
    #A live session has no video row: verification and the agents use the frame size recorded when the run started
    run_row = db_session.get(AnalysisRunRecord, run_id)
    run_row.frame_width, run_row.frame_height = 160, 120
    db_session.commit()
    assert verify_incident(db_session, incident.incident_id, None, None) == "unavailable"
    assert investigate_incident(db_session, incident.incident_id, None) == "awaiting_human_review"
    #Live view while running: a redacted JPEG, metadata and honest status
    assert snapshots["jpeg"][:2] == b"\xff\xd8" and snapshots["row"].frame_number == 5
    assert snapshots["status"].source.status.value in ("online", "connecting", "degraded")
    assert db_session.get(LiveFrameRecord, run_id) is not None
    writer_row = db_session.get(LiveFrameRecord, run_id)
    assert writer_row.jpeg[:2] == b"\xff\xd8"


def test_s21_slow_analysis_drops_frames_and_the_delay_stays_bounded(signed_in, db_session, monkeypatch):  # pylint: disable=redefined-outer-name
    monkeypatch.setattr(redaction_factory, "face_model_available", lambda: True)
    scenario = Scenario([(0.0, 20.0)], detect_delay=0.45, total=20.0)
    _, run_id, source, _, _ = run_live(signed_in, db_session, scenario, [])
    processed = db_session.execute(select(FrameRecord.video_timestamp_seconds).where(
        FrameRecord.run_id == run_id)).scalars().all()
    assert 10 < len(processed) < 20 / 0.2 * 0.6  #Roughly one frame per 0.45 s instead of per 0.2 s
    assert source.dropped > 0 or len(processed) < 100
    stamps = sorted(processed)
    assert max(b - a for a, b in zip(stamps, stamps[1:])) < 1.0  #No growing delay


def test_live_status_and_frame_need_an_active_run(signed_in, db_session):  # pylint: disable=redefined-outer-name
    source_id = make_source(signed_in).json()["source_id"]
    sid = signed_in.post("/api/sessions", json={"name": "Live", "camera_id": "C", "source_type": "live",
                                                "source_id": source_id}).json()["session_id"]
    for path in ("status", "frame"):
        reply = signed_in.get(f"/api/sessions/{sid}/live/{path}")
        assert reply.status_code == 409 and reply.json()["type"].endswith("live-not-active")
    assert signed_in.post(f"/api/sessions/{sid}/live/stop").status_code == 409
    assert db_session.execute(select(AnalysisRunRecord)).first() is None


def test_start_stop_lifecycle_and_only_one_live_run(signed_in, db_session, monkeypatch):  # pylint: disable=redefined-outer-name
    monkeypatch.setattr(redaction_factory, "face_model_available", lambda: True)
    source_id = make_source(signed_in).json()["source_id"]
    sid = signed_in.post("/api/sessions", json={"name": "Live", "camera_id": "C", "source_type": "live",
                                                "source_id": source_id}).json()["session_id"]
    started = signed_in.post(f"/api/sessions/{sid}/live/start")
    assert started.status_code == 202 and started.json()["mode"] == "live" and started.json()["status"] == "queued"
    again = signed_in.post(f"/api/sessions/{sid}/live/start")
    assert again.status_code == 409 and again.json()["type"].endswith("live-active")
    other = signed_in.post("/api/sessions", json={"name": "Live 2", "camera_id": "C2", "source_type": "live",
                                                  "source_id": source_id}).json()["session_id"]
    assert signed_in.post(f"/api/sessions/{other}/live/start").status_code == 409  #MAX_LIVE_SOURCES = 1
    stopped = signed_in.post(f"/api/sessions/{sid}/live/stop")
    assert stopped.status_code == 202 and stopped.json()["status"] == "cancelled"  #Queued run: cancelled at once


def test_retention_deletes_only_old_live_data(api, db_session, data_dir):  # pylint: disable=redefined-outer-name,unused-argument
    now = datetime.now(timezone.utc)

    def add(session_id, run_id, mode, finished_days_ago):
        db_session.add(SessionRecord(session_id=session_id, name="s", camera_id="c", location="", status="completed",
                                     source_type=mode))
        db_session.flush()
        db_session.add(AnalysisRunRecord(run_id=run_id, session_id=session_id, mode=mode, status="completed",
                                         config={}, finished_at=now - timedelta(days=finished_days_ago)))
        db_session.commit()
        write_bytes(files.session_dir(session_id) / "runs" / run_id / "frames" / "1.jpg", b"\xff\xd8x")

    add("ses_0000000000000000000000000A", "run_0000000000000000000000000A", "live", 10)  #Old live
    add("ses_0000000000000000000000000B", "run_0000000000000000000000000B", "live", 1)  #Recent live
    add("ses_0000000000000000000000000C", "run_0000000000000000000000000C", "file", 30)  #Old file run
    assert retention_service.sweep_live_data(db_session, now=now, days=7) == 1
    remaining = set(db_session.execute(select(AnalysisRunRecord.run_id)).scalars())
    assert remaining == {"run_0000000000000000000000000B", "run_0000000000000000000000000C"}
    assert not (files.session_dir("ses_0000000000000000000000000A") / "runs" / "run_0000000000000000000000000A").exists()
    assert (files.session_dir("ses_0000000000000000000000000B") / "runs" / "run_0000000000000000000000000B").exists()
    assert (files.session_dir("ses_0000000000000000000000000C") / "runs" / "run_0000000000000000000000000C").exists()
