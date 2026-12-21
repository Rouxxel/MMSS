"""
#############################################################################
### Phase 1 API tests
###
### @file test_phase1_api.py
### @author Sebastian Russo
### @date 2026
#############################################################################

Sessions, video upload and streaming, zones and scenarios against the test
database and a temporary data directory.
"""

#Native imports
from pathlib import Path

#Third-party imports
import cv2
import numpy as np
import pytest

#Other files imports
from src.core_specs.configuration.settings import get_settings
from src.models.enums import ObjectGroup
from src.models.system import DetectorInfo
from src.redaction import factory as redaction_factory
from src.resources.storage import files
from src.services import detectors_service
from src.utils.secure_file_io import PathSecurityError
from tests.conftest import prepare_uploaded_video

SESSION_BODY = {"name": "Warehouse", "camera_id": "SIM-CAM-01", "location": "Dock"}
ZONE = {
    "name": "Restricted", "polygon": [[0.2, 0.2], [0.8, 0.2], [0.8, 0.8], [0.2, 0.8]],
    "rules": {"alert_on_entry": False, "dwell_threshold_seconds": 30.0},
}


@pytest.fixture()
def api(db_client, data_dir):  # pylint: disable=unused-argument
    """Client with DB and data dir ready."""
    return db_client


@pytest.fixture(scope="session")
def mp4_bytes(tmp_path_factory) -> bytes:
    """A 3 second synthetic MP4 (mp4v), 10 fps, 64x48."""
    path = tmp_path_factory.mktemp("vid") / "t.mp4"
    writer = cv2.VideoWriter(str(path), cv2.VideoWriter_fourcc(*"mp4v"), 10.0, (64, 48))
    for i in range(30):
        writer.write(np.full((48, 64, 3), i * 8 % 255, dtype=np.uint8))
    writer.release()
    return path.read_bytes()


def make_session(api) -> str:
    response = api.post("/api/sessions", json=SESSION_BODY)
    assert response.status_code == 201
    return response.json()["session_id"]


def upload(api, sid: str, data: bytes, name="clip.mp4", ctype="video/mp4"):
    return api.post(f"/api/sessions/{sid}/video", files={"file": (name, data, ctype)})


"""SESSIONS-----------------------------------------------------------"""
def test_session_crud_and_pagination(api):
    ids = [make_session(api) for _ in range(3)]
    first = api.get("/api/sessions", params={"limit": 2}).json()
    assert len(first["items"]) == 2 and first["next_cursor"]
    second = api.get("/api/sessions", params={"limit": 2, "cursor": first["next_cursor"]}).json()
    seen = [i["session_id"] for i in first["items"] + second["items"]]
    assert len(seen) == len(set(seen))
    assert seen == sorted(seen, reverse=True)
    assert set(ids) <= set(seen) or second["next_cursor"]
    detail = api.get(f"/api/sessions/{ids[0]}").json()
    assert detail["video"] is None and detail["zones"] == []


def test_session_validation_and_not_found(api):
    assert api.post("/api/sessions", json={"name": "", "camera_id": "bad id!"}).status_code == 422
    unknown = "ses_" + "0" * 26
    response = api.get(f"/api/sessions/{unknown}")
    assert response.status_code == 404
    assert response.headers["content-type"].startswith("application/problem+json")


def test_live_session_rejected_when_disabled(api):
    response = api.post("/api/sessions", json={**SESSION_BODY, "source_type": "live", "source_id": "src_" + "0" * 26})
    assert response.status_code == 409
    assert response.json()["type"].endswith("/live-disabled")


def test_delete_session_removes_files(api, mp4_bytes):
    sid = make_session(api)
    assert upload(api, sid, mp4_bytes).status_code == 201
    assert files.original_upload_path(sid).is_file()
    prepare_uploaded_video(sid)
    assert files.video_path(sid).is_file() and not files.original_upload_path(sid).exists()
    assert api.delete(f"/api/sessions/{sid}").status_code == 204
    assert not files.session_dir(sid).exists()
    assert api.get(f"/api/sessions/{sid}").status_code == 404


"""VIDEO-----------------------------------------------------------"""
def test_upload_ok_and_status_flow(api, mp4_bytes):
    sid = make_session(api)
    response = upload(api, sid, mp4_bytes)
    assert response.status_code == 201
    body = response.json()
    assert body["width"] == 64 and body["height"] == 48
    assert body["fps"] == pytest.approx(10.0)
    assert body["timestamp_source"] in {"container", "computed"}
    assert api.get(f"/api/sessions/{sid}").json()["session"]["status"] == "video_uploaded"


def test_upload_twice_conflicts(api, mp4_bytes):
    sid = make_session(api)
    assert upload(api, sid, mp4_bytes).status_code == 201
    response = upload(api, sid, mp4_bytes)
    assert response.status_code == 409 and response.json()["type"].endswith("/video-already-uploaded")


def test_upload_wrong_type_415(api, mp4_bytes):
    sid = make_session(api)
    assert upload(api, sid, mp4_bytes, name="clip.avi").status_code == 415
    assert upload(api, sid, mp4_bytes, ctype="text/plain").status_code == 415


def test_upload_garbage_422_and_cleanup(api):
    sid = make_session(api)
    response = upload(api, sid, b"not a video at all" * 100)
    assert response.status_code == 422 and response.json()["type"].endswith("/video-invalid")
    assert not files.video_path(sid).exists()
    assert upload(api, sid, b"x").status_code == 422  #Session remains usable


def test_upload_too_large_413(api, mp4_bytes, monkeypatch):
    monkeypatch.setattr(get_settings(), "max_upload_mb", 0)
    sid = make_session(api)
    response = upload(api, sid, mp4_bytes)
    assert response.status_code == 413 and response.json()["type"].endswith("/video-too-large")
    assert not files.video_path(sid).exists()
    assert not list(Path(files.session_dir(sid)).rglob("*.part"))


def test_upload_too_long_422(api, mp4_bytes, monkeypatch):
    monkeypatch.setattr(get_settings(), "max_video_seconds", 1)
    sid = make_session(api)
    response = upload(api, sid, mp4_bytes)
    assert response.status_code == 422 and response.json()["type"].endswith("/video-too-long")
    assert not files.video_path(sid).exists()


def test_content_length_rejected_early(api, monkeypatch):
    monkeypatch.setattr(get_settings(), "max_upload_mb", 1)
    sid = make_session(api)
    response = api.post(
        f"/api/sessions/{sid}/video", content=b"x", headers={"content-length": str(50 * 1024 * 1024),
                                                             "content-type": "multipart/form-data; boundary=x"},
    )
    assert response.status_code in {413, 422, 400}


def test_range_streaming(api, mp4_bytes):
    sid = make_session(api)
    upload(api, sid, mp4_bytes)
    prepare_uploaded_video(sid)
    stored = files.video_path(sid).read_bytes()  #The redacted WebM, not the upload
    assert stored != mp4_bytes
    url = f"/api/sessions/{sid}/video"
    full = api.get(url)
    assert full.status_code == 200 and full.headers["accept-ranges"] == "bytes"
    assert full.content == stored
    part = api.get(url, headers={"Range": "bytes=0-99"})
    assert part.status_code == 206
    assert part.headers["content-range"] == f"bytes 0-99/{len(stored)}"
    assert part.content == stored[:100]
    tail = api.get(url, headers={"Range": "bytes=-50"})
    assert tail.status_code == 206 and tail.content == stored[-50:]
    bad = api.get(url, headers={"Range": f"bytes={len(stored) + 10}-"})
    assert bad.status_code == 416 and bad.headers["content-range"] == f"bytes */{len(stored)}"


def test_stream_refused_while_preparing_then_206_once_ready(api, mp4_bytes):
    sid = make_session(api)
    assert upload(api, sid, mp4_bytes).json()["status"] == "preparing"
    url = f"/api/sessions/{sid}/video"
    for headers in ({}, {"Range": "bytes=0-99"}):
        response = api.get(url, headers=headers)
        assert response.status_code == 409 and response.json()["type"].endswith("/video-not-ready")
        assert response.headers["content-type"].startswith("application/problem+json")
    assert not files.video_path(sid).exists()  #No unredacted file sits at the stored path
    prepare_uploaded_video(sid)
    part = api.get(url, headers={"Range": "bytes=0-99"})
    assert part.status_code == 206 and part.content == files.video_path(sid).read_bytes()[:100]


def test_run_refused_while_preparing_then_accepted_once_ready(api, mp4_bytes, monkeypatch):
    monkeypatch.setattr(redaction_factory, "face_model_available", lambda: True)
    monkeypatch.setattr(detectors_service, "list_detectors", lambda: [DetectorInfo(  #CI has no weights
        name="general", groups=[ObjectGroup.PERSON], model="rfdetr-nano", available=True, every_n_frames=1)])
    sid = make_session(api)
    upload(api, sid, mp4_bytes)
    assert api.put(f"/api/sessions/{sid}/zones", json={"zones": [ZONE]}).status_code == 200
    refused = api.post(f"/api/sessions/{sid}/analyze")
    assert refused.status_code == 409 and refused.json()["type"].endswith("/video-not-ready")
    assert api.get(f"/api/sessions/{sid}/runs").json()["items"] == []
    prepare_uploaded_video(sid)
    assert api.post(f"/api/sessions/{sid}/analyze").status_code == 202


def test_stream_without_video_404(api):
    sid = make_session(api)
    assert api.get(f"/api/sessions/{sid}/video").status_code == 404


"""ZONES AND SCENARIOS-----------------------------------------------------------"""
def test_zones_flow_sets_ready(api, mp4_bytes):
    sid = make_session(api)
    upload(api, sid, mp4_bytes)
    response = api.put(f"/api/sessions/{sid}/zones", json={"zones": [ZONE]})
    assert response.status_code == 200
    zone = response.json()["zones"][0]
    assert zone["zone_id"].startswith("zon_") and zone["rules"]["groups"] == ["person"]
    assert api.get(f"/api/sessions/{sid}").json()["session"]["status"] == "ready"
    again = api.put(f"/api/sessions/{sid}/zones", json={"zones": [{**ZONE, "zone_id": zone["zone_id"]}]})
    assert again.json()["zones"][0]["zone_id"] == zone["zone_id"]
    assert api.get(f"/api/sessions/{sid}/zones").json()["zones"][0]["name"] == "Restricted"
    api.put(f"/api/sessions/{sid}/zones", json={"zones": []})
    assert api.get(f"/api/sessions/{sid}").json()["session"]["status"] == "video_uploaded"


def test_zone_invalid_422(api):
    sid = make_session(api)
    bow_tie = {**ZONE, "polygon": [[0.1, 0.1], [0.9, 0.9], [0.9, 0.1], [0.1, 0.9]]}
    response = api.put(f"/api/sessions/{sid}/zones", json={"zones": [bow_tie]})
    assert response.status_code == 422 and response.json()["type"].endswith("/zone-invalid")
    two = api.put(f"/api/sessions/{sid}/zones", json={"zones": [ZONE, ZONE]})
    assert two.status_code == 422 and two.json()["type"].endswith("/zone-invalid")
    out = api.put(f"/api/sessions/{sid}/zones", json={"zones": [{**ZONE, "polygon": [[0, 0], [2, 0], [1, 1]]}]})
    assert out.status_code == 422


def test_scenarios_preset_can_be_applied(api):
    items = api.get("/api/scenarios").json()["items"]
    preset = next(i for i in items if i["scenario_id"] == "warehouse-demo")
    sid = make_session(api)
    assert api.put(f"/api/sessions/{sid}/zones", json={"zones": preset["zones"]}).status_code == 200


def test_stats_counts(api, mp4_bytes):
    before = api.get("/api/stats").json()
    sid = make_session(api)
    upload(api, sid, mp4_bytes)
    after = api.get("/api/stats").json()
    assert after["sessions"] == before["sessions"] + 1
    assert after["videos_processed"] == before["videos_processed"] + 1


"""STORAGE CONFINEMENT-----------------------------------------------------------"""
def test_stream_to_file_rejects_escape(data_dir, tmp_path):
    import io
    with pytest.raises(PathSecurityError):
        files.stream_to_file(tmp_path / "evil.bin", io.BytesIO(b"x"), 10)
    with pytest.raises(PathSecurityError):
        files.stream_to_file(data_dir / ".." / "evil.bin", io.BytesIO(b"x"), 10)
    with pytest.raises(PathSecurityError):
        files.session_dir("../../etc")


def test_stream_to_file_cap_leaves_nothing(data_dir):
    import io
    dest = data_dir / "sessions" / "capcheck" / "a.bin"
    with pytest.raises(files.UploadTooLarge):
        files.stream_to_file(dest, io.BytesIO(b"x" * 100), 10, chunk_size=8)
    assert not dest.exists() and not list(dest.parent.glob("*.part"))
