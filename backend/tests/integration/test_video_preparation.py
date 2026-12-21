"""
#############################################################################
### Video preparation tests
###
### @file test_video_preparation.py
### @author Sebastian Russo
### @date 2026
#############################################################################

An upload is stored as a raw original and a queued `prepare_video` job; one worker
iteration replaces it with the redacted WebM/VP8 file and deletes the original. A
failing redactor and a stale job both leave the video `failed` with a fixed label and
no original on disk. These tests commit (the worker uses its own sessions), so they
clean up their own rows.
"""

#Native imports
from datetime import datetime, timedelta, timezone

#Third-party imports
import cv2
import numpy as np
import pytest
from fastapi.testclient import TestClient
from sqlalchemy import delete, select
from sqlalchemy.orm import Session as DbSession, sessionmaker

#Other files imports
import worker
from main import app
from src.jobs import queue
from src.models.enums import ObjectGroup
from src.perception.bank import DetectorBank
from src.perception.types import Detection
from src.redaction.redactor import FakeRedactor
from src.redaction.types import PixelBox
from src.resources.db.models import JobRecord, SessionRecord, VideoRecord
from src.resources.db.session import get_db
from src.resources.storage import files

W, H, FPS, FRAMES = 128, 96, 10.0, 30
FACE = (16, 12, 56, 52)  #x1, y1, x2, y2 of the noisy "face" the redactor must pixelate


@pytest.fixture(scope="module")
def face_mp4(tmp_path_factory) -> bytes:
    """3 s, 10 fps, 128x96 MP4 with a high-variance rectangle where the 'face' is."""
    path = tmp_path_factory.mktemp("prep") / "face.mp4"
    writer = cv2.VideoWriter(str(path), cv2.VideoWriter_fourcc(*"mp4v"), FPS, (W, H))
    rng = np.random.default_rng(11)
    for _ in range(FRAMES):
        frame = np.full((H, W, 3), 90, dtype=np.uint8)
        x1, y1, x2, y2 = FACE
        frame[y1:y2, x1:x2] = rng.integers(0, 255, (y2 - y1, x2 - x1, 3), dtype=np.uint8)
        writer.write(frame)
    writer.release()
    return path.read_bytes()


@pytest.fixture()
def real_db(db_engine, data_dir, monkeypatch):  # pylint: disable=unused-argument
    """API and worker on committing sessions of the test database; rows removed afterwards."""
    with DbSession(db_engine) as db:
        db.execute(delete(JobRecord).where(JobRecord.type == "prepare_video"))
        db.commit()

    def get_real_db():
        db = DbSession(db_engine)
        try:
            yield db
        finally:
            db.close()

    monkeypatch.setattr(worker, "_session", sessionmaker(bind=db_engine, expire_on_commit=False, autoflush=False))
    monkeypatch.setattr(worker, "cached_bank", lambda: DetectorBank([]))
    monkeypatch.setattr(worker, "cached_prepare_redactor",
                        lambda: FakeRedactor(lambda _n: ([PixelBox(*FACE)], [])))
    app.dependency_overrides[get_db] = get_real_db
    created: list[str] = []
    yield TestClient(app), created
    app.dependency_overrides.pop(get_db, None)
    with DbSession(db_engine) as db:
        db.execute(delete(JobRecord).where(JobRecord.type == "prepare_video"))
        if created:
            db.execute(delete(SessionRecord).where(SessionRecord.session_id.in_(created)))
        db.commit()
    for sid in created:
        files.delete_session_files(sid)


def upload(real_db, mp4: bytes) -> str:
    client, created = real_db
    sid = client.post("/api/sessions", json={"name": "Prep", "camera_id": "SIM-CAM-01"}).json()["session_id"]
    created.append(sid)
    response = client.post(f"/api/sessions/{sid}/video", files={"file": ("a.mp4", mp4, "video/mp4")})
    assert response.status_code == 201
    assert response.json()["status"] == "preparing" and response.json()["preparation_error"] is None
    return sid


def video_of(engine, sid: str) -> VideoRecord:
    with DbSession(engine) as db:
        return db.execute(select(VideoRecord).where(VideoRecord.session_id == sid)).scalar_one()


def job_of(engine, sid: str) -> JobRecord:
    with DbSession(engine) as db:
        return db.execute(select(JobRecord).where(JobRecord.session_id == sid)).scalar_one()


def region_var(image: np.ndarray) -> float:
    x1, y1, x2, y2 = FACE
    return float(image[y1 + 2:y2 - 2, x1 + 2:x2 - 2].astype(float).var())


def test_upload_queues_a_prepare_job_and_keeps_the_original(real_db, db_engine, face_mp4):
    sid = upload(real_db, face_mp4)
    assert files.original_upload_path(sid).is_file()
    job = job_of(db_engine, sid)
    assert job.type == "prepare_video" and job.status == "queued" and job.run_id is None
    assert video_of(db_engine, sid).status == "preparing"


def test_worker_prepares_the_redacted_video_and_deletes_the_original(real_db, db_engine, face_mp4):
    sid = upload(real_db, face_mp4)
    assert worker.process_one("prepare_video") is True

    video = video_of(db_engine, sid)
    assert video.status == "ready" and video.preparation_error is None
    assert video.content_type == "video/webm" and video.codec == "VP80"
    stored = files.video_path(sid)
    assert stored.is_file() and stored.suffix == ".webm"
    assert video.size_bytes == stored.stat().st_size
    assert video.frame_count == FRAMES
    assert not files.original_upload_path(sid).exists()
    assert job_of(db_engine, sid).status == "succeeded"

    client, _ = real_db
    body = client.get(f"/api/sessions/{sid}").json()["video"]
    assert body["status"] == "ready" and body["content_type"] == "video/webm"
    #The redacted file is streamed with its stored content type
    ranged = client.get(f"/api/sessions/{sid}/video", headers={"Range": "bytes=0-99"})
    assert ranged.status_code == 206 and ranged.headers["content-type"] == "video/webm"
    assert ranged.headers["content-range"] == f"bytes 0-99/{stored.stat().st_size}" and len(ranged.content) == 100
    #Only redacted pixels are stored: the face region is pixelated in every frame
    cap = cv2.VideoCapture(str(stored))
    frames = []
    while True:
        ok, image = cap.read()
        if not ok:
            break
        frames.append(image)
    cap.release()
    assert len(frames) == FRAMES
    assert all(region_var(image) < 600 for image in frames)


@pytest.mark.parametrize("redactor_factory, label", [
    (lambda: FakeRedactor(fail_on=lambda n: n == 5), "redaction_failed"),
    (lambda: (_ for _ in ()).throw(RuntimeError("no face model")), "redaction_unavailable"),
])
def test_failed_preparation_marks_failed_and_deletes_the_original(
        real_db, db_engine, face_mp4, monkeypatch, redactor_factory, label):
    monkeypatch.setattr(worker, "cached_prepare_redactor", redactor_factory)
    sid = upload(real_db, face_mp4)
    assert worker.process_one("prepare_video") is True

    video = video_of(db_engine, sid)
    assert video.status == "failed" and video.preparation_error == label
    assert not files.original_upload_path(sid).exists()
    assert not files.video_path(sid).exists()
    assert not list(files.video_path(sid).parent.glob("*.webm"))  #No partial transcode left behind
    job = job_of(db_engine, sid)
    assert job.status == "failed" and job.error == f"PreparationFailed: {label}"  #Fixed text, no exception detail


def test_stale_prepare_job_is_failed_and_the_original_deleted(real_db, db_engine, face_mp4):
    sid = upload(real_db, face_mp4)
    with DbSession(db_engine) as db:
        claimed = queue.claim(db, ["prepare_video"])  #The worker died right after claiming it
        assert claimed is not None and claimed.session_id == sid
        job_id = claimed.job_id
    assert files.original_upload_path(sid).is_file()
    with DbSession(db_engine) as db:
        assert queue.sweep_stale(db) == []  #Fresh heartbeat
        assert queue.sweep_stale(db, now=datetime.now(timezone.utc) + timedelta(seconds=120)) == [job_id]

    video = video_of(db_engine, sid)
    assert video.status == "failed" and video.preparation_error == "stale"
    assert not files.original_upload_path(sid).exists()
    assert not files.video_path(sid).exists()
    assert job_of(db_engine, sid).error == "worker heartbeat lost"


def test_stale_sweep_keeps_a_video_that_is_already_ready(real_db, db_engine, face_mp4):
    """The worker died after marking the video ready but before finishing the job."""
    sid = upload(real_db, face_mp4)
    with DbSession(db_engine) as db:
        claimed = queue.claim(db, ["prepare_video"])
        job_id = claimed.job_id
    worker.handle_prepare_video(claimed)
    with DbSession(db_engine) as db:
        assert queue.sweep_stale(db, now=datetime.now(timezone.utc) + timedelta(seconds=120)) == [job_id]
    assert video_of(db_engine, sid).status == "ready"
    assert files.video_path(sid).is_file()


class _CountingDetector:
    name = "general"
    available = True

    def __init__(self):
        self.calls: list[int] = []

    def detect(self, image_bgr, frame_number, min_confidence, person_boxes=None):  # pylint: disable=unused-argument
        self.calls.append(frame_number)
        if frame_number != 0:
            return []
        return [Detection(box=PixelBox(0, 0, 10, 10), confidence=0.9, class_name="car",
                          object_group=ObjectGroup.VEHICLE, source_detector="general")]


def test_strided_detector_reuses_the_last_boxes_between_strides():
    inner = _CountingDetector()
    strided = worker.StridedDetector(inner, 5)
    results = [strided.detect(None, n, 0.25) for n in range(11)]
    assert inner.calls == [0, 5, 10]
    assert all(len(r) == 1 for r in results[:5]) and all(r == [] for r in results[5:])
    assert worker.detector_stride(25.0) == 12 and worker.detector_stride(10.0) == 5 and worker.detector_stride(1.0) == 1
