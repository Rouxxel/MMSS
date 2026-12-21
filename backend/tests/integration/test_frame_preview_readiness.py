"""
#############################################################################
### Frame preview readiness tests
###
### @file test_frame_preview_readiness.py
### @author Sebastian Russo
### @date 2026
#############################################################################

The preview frame is refused with 409 video-not-ready while the uploaded video is
still preparing or failed (QF-04), and is served once the video is ready.
"""

#Third-party imports
import cv2
import numpy as np
import pytest
from sqlalchemy import select

#Other files imports
from src.models.enums import VideoStatus
from src.redaction import factory as redaction_factory
from src.redaction.redactor import FakeRedactor
from src.resources.db.models import VideoRecord
from tests.conftest import prepare_uploaded_video


@pytest.fixture()
def api(db_client, data_dir, monkeypatch):  # pylint: disable=unused-argument
    """Client with DB, data dir, the face model reported as available and a no-op redactor."""
    monkeypatch.setattr(redaction_factory, "face_model_available", lambda: True)
    monkeypatch.setattr(redaction_factory, "build_redactor", FakeRedactor)
    return db_client


@pytest.fixture(scope="session")
def clip(tmp_path_factory) -> bytes:
    """2 s, 10 fps, 64x48 synthetic mp4v clip."""
    path = tmp_path_factory.mktemp("preview") / "clip.mp4"
    writer = cv2.VideoWriter(str(path), cv2.VideoWriter_fourcc(*"mp4v"), 10.0, (64, 48))
    for i in range(20):
        writer.write(np.full((48, 64, 3), 40 + i * 5, dtype=np.uint8))
    writer.release()
    return path.read_bytes()


def uploaded_session(api, clip: bytes) -> str:
    sid = api.post("/api/sessions", json={"name": "S", "camera_id": "SIM-CAM-01"}).json()["session_id"]
    assert api.post(f"/api/sessions/{sid}/video", files={"file": ("a.mp4", clip, "video/mp4")}).status_code == 201
    return sid


def preview(api, sid: str):
    return api.get(f"/api/sessions/{sid}/preview-frame", params={"t": 0.5})


def test_preview_is_409_while_preparing_and_200_when_ready(api, clip):
    sid = uploaded_session(api, clip)
    response = preview(api, sid)
    assert response.status_code == 409 and response.json()["type"].endswith("/video-not-ready")
    prepare_uploaded_video(sid)
    response = preview(api, sid)
    assert response.status_code == 200 and response.headers["content-type"] == "image/jpeg"


def test_preview_is_409_when_video_failed(api, clip, db_session):
    sid = uploaded_session(api, clip)
    video = db_session.execute(select(VideoRecord).where(VideoRecord.session_id == sid)).scalar_one()
    video.status = VideoStatus.FAILED.value
    db_session.commit()
    response = preview(api, sid)
    assert response.status_code == 409 and response.json()["type"].endswith("/video-not-ready")


def test_preview_without_video_is_still_404(api):
    sid = api.post("/api/sessions", json={"name": "S", "camera_id": "SIM-CAM-01"}).json()["session_id"]
    assert preview(api, sid).status_code == 404
