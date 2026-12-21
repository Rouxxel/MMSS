"""
#############################################################################
### Phase 2 run tests
###
### @file test_phase2_runs.py
### @author Sebastian Russo
### @date 2026
#############################################################################

Runs endpoints, the redaction pipeline with a scripted redactor (including the
leak check on every stored JPEG and every image response), cancel, fail-closed
and the preview frame.
"""

#Native imports
from contextlib import contextmanager
from pathlib import Path

#Third-party imports
import cv2
import numpy as np
import pytest
from sqlalchemy import select

#Other files imports
from src.jobs import queue
from src.models.enums import ObjectGroup
from src.models.system import DetectorInfo
from src.perception.bank import DetectorBank
from src.perception.fake import PassthroughTracker
from src.pipeline.run_analysis import run_analysis as _run_analysis
from src.redaction import factory as redaction_factory
from src.redaction.redactor import FakeRedactor
from src.redaction.types import PixelBox
from src.resources.db.models import AnalysisRunRecord, FrameRecord, JobRecord
from src.resources.storage import frame_store
from src.services import detectors_service
from tests.conftest import prepare_uploaded_video

#The "face": a noisy rectangle (x1, y1, x2, y2) that the scripted redactor must pixelate
FACE = (16, 12, 56, 52)
FACE_BOX = PixelBox(*FACE)
ZONE = {
    "name": "Restricted", "polygon": [[0.2, 0.2], [0.8, 0.2], [0.8, 0.8], [0.2, 0.8]],
    "rules": {"alert_on_entry": False, "dwell_threshold_seconds": 30.0},
}


@pytest.fixture()
def api(db_client, data_dir, monkeypatch):  # pylint: disable=unused-argument
    """Client with DB, data dir and the face model reported as available."""
    monkeypatch.setattr(redaction_factory, "face_model_available", lambda: True)
    monkeypatch.setattr(detectors_service, "list_detectors", lambda: [DetectorInfo(
        name="general", groups=[ObjectGroup.PERSON], model="rfdetr-nano", available=True, every_n_frames=1)])
    return db_client


@pytest.fixture(scope="session")
def face_mp4(tmp_path_factory) -> bytes:
    """3 s, 10 fps, 128x96 video with a high-variance noisy rectangle where the 'face' is."""
    path = tmp_path_factory.mktemp("face") / "face.mp4"
    writer = cv2.VideoWriter(str(path), cv2.VideoWriter_fourcc(*"mp4v"), 10.0, (128, 96))
    rng = np.random.default_rng(7)
    for _ in range(30):
        frame = np.full((96, 128, 3), 90, dtype=np.uint8)
        x1, y1, x2, y2 = FACE
        frame[y1:y2, x1:x2] = rng.integers(0, 255, (y2 - y1, x2 - x1, 3), dtype=np.uint8)
        writer.write(frame)
    writer.release()
    return path.read_bytes()


def ready_session(api, mp4: bytes) -> str:
    sid = api.post("/api/sessions", json={"name": "S", "camera_id": "SIM-CAM-01"}).json()["session_id"]
    assert api.post(f"/api/sessions/{sid}/video", files={"file": ("a.mp4", mp4, "video/mp4")}).status_code == 201
    prepare_uploaded_video(sid)
    assert api.put(f"/api/sessions/{sid}/zones", json={"zones": [ZONE]}).status_code == 200
    return sid


def start(api, sid: str, **body):
    return api.post(f"/api/sessions/{sid}/analyze", json=body or None)


def run_analysis(session_factory, run_id, job_id, redactor):
    """Phase 2 behavior: no detections, only redaction and frame storage."""
    return _run_analysis(session_factory, run_id, job_id, redactor, DetectorBank([]), lambda cfg: PassthroughTracker())


def shared(db_session):
    """A session factory that hands out the test's rollback session without closing it."""
    @contextmanager
    def factory():
        yield db_session
    return factory


def job_of(db_session, run_id: str) -> str:
    return db_session.execute(select(JobRecord.job_id).where(JobRecord.run_id == run_id)).scalar_one()


def face_redactor(**kwargs):
    return FakeRedactor(lambda _n: ([FACE_BOX], []), **kwargs)


def region_var(jpeg: bytes) -> float:
    image = cv2.imdecode(np.frombuffer(jpeg, np.uint8), cv2.IMREAD_COLOR)
    x1, y1, x2, y2 = FACE
    return float(image[y1 + 2:y2 - 2, x1 + 2:x2 - 2].astype(float).var())


"""ENDPOINTS-----------------------------------------------------------"""
def test_analyze_requires_video_and_zone(api):
    sid = api.post("/api/sessions", json={"name": "S", "camera_id": "C1"}).json()["session_id"]
    response = start(api, sid)
    assert response.status_code == 409 and response.json()["type"].endswith("/session-not-ready")


def test_analyze_conflict_while_active_and_snapshot(api, face_mp4):
    sid = ready_session(api, face_mp4)
    first = start(api, sid, sampling_fps=10, confidence_threshold=0.5)
    assert first.status_code == 202
    body = first.json()
    assert body["status"] == "queued"
    assert body["config"]["sampling_fps"] == 10 and body["config"]["confidence_threshold"] == 0.5
    assert body["config"]["zones"][0]["name"] == "Restricted"
    assert body["config"]["redaction"]["face_model"] == "yunet"
    assert first.headers["location"].endswith(f"run_id={body['run_id']}")
    second = start(api, sid)
    assert second.status_code == 409 and second.json()["type"].endswith("/run-active")


def test_analyze_refused_without_face_model(api, face_mp4, monkeypatch):
    sid = ready_session(api, face_mp4)
    monkeypatch.setattr(redaction_factory, "face_model_available", lambda: False)
    response = start(api, sid)
    assert response.status_code == 503 and response.json()["type"].endswith("/redaction-unavailable")


def test_unknown_detector_is_422(api, face_mp4):
    sid = ready_session(api, face_mp4)
    response = start(api, sid, detectors=["does-not-exist"])
    assert response.status_code == 422 and response.json()["type"].endswith("/detector-unavailable")


def test_cancel_queued_run_and_cancel_finished_run(api, face_mp4):
    sid = ready_session(api, face_mp4)
    run_id = start(api, sid).json()["run_id"]
    cancelled = api.post(f"/api/runs/{run_id}/cancel")
    assert cancelled.status_code == 202 and cancelled.json()["status"] == "cancelled"
    again = api.post(f"/api/runs/{run_id}/cancel")
    assert again.status_code == 409 and again.json()["type"].endswith("/run-not-active")
    assert api.post("/api/runs/run_" + "0" * 26 + "/cancel").status_code == 404
    assert start(api, sid).status_code == 202  #A new run is allowed after cancelling


def test_status_and_runs_list(api, face_mp4):
    sid = ready_session(api, face_mp4)
    assert api.get(f"/api/sessions/{sid}/status").status_code == 404  #No runs yet
    run_id = start(api, sid).json()["run_id"]
    status = api.get(f"/api/sessions/{sid}/status").json()
    assert status["run_id"] == run_id and status["status"] == "queued"
    assert status["redaction"] == {"frames_redacted": 0, "frames_dropped": 0, "faces_blurred": 0, "plates_blurred": 0}
    assert api.get(f"/api/sessions/{sid}/runs").json()["items"][0]["run_id"] == run_id
    assert api.get(f"/api/sessions/{sid}").json()["session"]["latest_run_id"] == run_id


"""PIPELINE AND LEAK CHECK-----------------------------------------------------------"""
def test_run_stores_only_blurred_frames(api, db_session, face_mp4, tmp_path):
    sid = ready_session(api, face_mp4)
    run_id = start(api, sid, sampling_fps=10).json()["run_id"]
    status = run_analysis(shared(db_session), run_id, job_of(db_session, run_id), face_redactor())
    assert status == "completed"

    run = api.get(f"/api/sessions/{sid}/status").json()
    assert run["status"] == "completed" and run["progress"]["frames_total"] == 30
    assert run["progress"]["frames_processed"] == 30 and run["progress"]["percent"] == 100.0
    assert run["redaction"] == {"frames_redacted": 30, "frames_dropped": 0, "faces_blurred": 30, "plates_blurred": 0}

    stored = list(db_session.execute(select(FrameRecord.frame_number).where(FrameRecord.run_id == run_id)).scalars())
    assert sorted(stored) == list(range(30))
    jpegs = list((Path(frame_store.frame_path(sid, run_id, 0)).parent).glob("*.jpg"))
    assert len(jpegs) == 30
    #INV-13/14: every JPEG on disk and every image response has the face region pixelated
    for path in jpegs:
        assert region_var(path.read_bytes()) < 600, path.name
    for number in (0, 15, 29):
        response = api.get(f"/api/runs/{run_id}/frames/{number}")
        assert response.status_code == 200 and response.headers["content-type"] == "image/jpeg"
        assert region_var(response.content) < 600
    #The original upload really does contain that detail (so the check above means something).
    #The stored video is the prepared WebM now, so decode the upload bytes the test still holds.
    original = tmp_path / "original.mp4"
    original.write_bytes(face_mp4)
    cap = cv2.VideoCapture(str(original))
    ok, raw = cap.read()
    cap.release()
    assert ok and raw[FACE[1] + 2:FACE[3] - 2, FACE[0] + 2:FACE[2] - 2].astype(float).var() > 2000
    assert api.get(f"/api/runs/{run_id}/frames/9999").status_code == 404


def test_run_can_be_cancelled_midway(api, db_session, face_mp4):
    sid = ready_session(api, face_mp4)
    run_id = start(api, sid, sampling_fps=10).json()["run_id"]
    job_id = job_of(db_session, run_id)

    def script(number):
        if number == 5:
            queue.request_cancel_for_run(db_session, run_id)
            db_session.commit()
        return [FACE_BOX], []

    status = run_analysis(shared(db_session), run_id, job_id, FakeRedactor(script))
    assert status == "cancelled"
    run = db_session.get(AnalysisRunRecord, run_id)
    assert run.status == "cancelled" and 5 <= run.frames_processed < 30 and run.finished_at is not None


def test_single_redaction_failure_drops_frame_and_run_continues(api, db_session, face_mp4):
    sid = ready_session(api, face_mp4)
    run_id = start(api, sid, sampling_fps=10).json()["run_id"]
    status = run_analysis(
        shared(db_session), run_id, job_of(db_session, run_id), face_redactor(fail_on=lambda n: n == 7)
    )
    assert status == "completed"
    run = db_session.get(AnalysisRunRecord, run_id)
    assert run.frames_failed == 1 and run.frames_dropped == 1 and run.frames_redacted == 29
    assert frame_store.read_frame(sid, run_id, 7) is None  #Nothing was stored for the failed frame
    assert api.get(f"/api/runs/{run_id}/frames/7").status_code == 404
    assert frame_store.read_frame(sid, run_id, 8) is not None


def test_many_failures_fail_the_run(api, db_session, face_mp4):
    sid = ready_session(api, face_mp4)
    run_id = start(api, sid, sampling_fps=10).json()["run_id"]
    status = run_analysis(
        shared(db_session), run_id, job_of(db_session, run_id), face_redactor(fail_on=lambda n: n % 2 == 0)
    )
    run = db_session.get(AnalysisRunRecord, run_id)
    assert status == "failed" and run.status == "failed" and "5%" in run.error
    for path in Path(frame_store.frame_path(sid, run_id, 0)).parent.glob("*.jpg"):
        assert region_var(path.read_bytes()) < 600  #Whatever was stored is blurred
        assert int(path.stem) % 2 == 1  #No failed (even) frame was ever written


"""PREVIEW AND HEALTH-----------------------------------------------------------"""
def test_preview_frame_is_redacted(api, face_mp4, monkeypatch):
    sid = ready_session(api, face_mp4)
    monkeypatch.setattr(redaction_factory, "build_redactor", face_redactor)
    response = api.get(f"/api/sessions/{sid}/preview-frame", params={"t": 1.0})
    assert response.status_code == 200 and response.headers["content-type"] == "image/jpeg"
    assert region_var(response.content) < 600


def test_preview_refused_without_redaction(api, face_mp4, monkeypatch):
    sid = ready_session(api, face_mp4)
    monkeypatch.setattr(redaction_factory, "face_model_available", lambda: False)
    response = api.get(f"/api/sessions/{sid}/preview-frame")
    assert response.status_code == 503 and response.json()["type"].endswith("/redaction-unavailable")


def test_preview_fails_closed_when_redactor_raises(api, face_mp4, monkeypatch):
    sid = ready_session(api, face_mp4)
    monkeypatch.setattr(redaction_factory, "build_redactor", lambda: FakeRedactor(fail_on=lambda n: True))
    assert api.get(f"/api/sessions/{sid}/preview-frame").status_code == 503


def test_health_reports_redaction_readiness(api, monkeypatch):
    assert api.get("/api/health").json()["redaction_ready"] is True
    monkeypatch.setattr(redaction_factory, "face_model_available", lambda: False)
    assert api.get("/api/health").json()["redaction_ready"] is False


"""REAL FACE MODEL-----------------------------------------------------------"""
def test_real_yunet_loads_and_finds_nothing_in_noise():
    model = Path("models/yunet.onnx")
    if not model.is_file():
        pytest.skip("run python scripts/download_weights.py --dest models")
    from src.redaction.faces import YuNetFaceDetector  # pylint: disable=import-outside-toplevel
    detector = YuNetFaceDetector(str(model))
    assert detector.detect(np.zeros((240, 320, 3), dtype=np.uint8)) == []
