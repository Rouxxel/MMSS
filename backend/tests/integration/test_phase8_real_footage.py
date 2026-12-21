"""
#############################################################################
### Phase 8 real-footage tests (slow)
###
### @file test_phase8_real_footage.py
### @author Sebastian Russo
### @date 2026
#############################################################################

Runs the real detector, tracker and face redactor on a real clip, twice, in-process. Clips are not
committed (see sample-videos/README.md): point `MMSS_TEST_CLIP` at the file. The golden values
belong to one specific clip, identified by its SHA-256, so the test skips for any other file.
Counts and priorities must match exactly; timestamps may differ by at most 1.0 s from the golden
values (a different CPU or library build can shift a box by a frame). Set `MMSS_UPDATE_GOLDEN=1`
to rewrite the golden file after an intended pipeline change.

Run:  MMSS_TEST_CLIP=path/to/people-walking.mp4 python -m pytest -m slow tests/integration/test_phase8_real_footage.py
"""

#Native imports
import hashlib
import json
import os
from pathlib import Path

#Third-party imports
import pytest
from sqlalchemy import select

from src.core_specs.configuration.settings import get_settings
from src.perception.bank import build_bank
from src.perception.tracking import ByteTrackAdapter
from src.pipeline.run_analysis import run_analysis
from src.redaction import factory as redaction_factory
from src.resources.db.models import EventRecord, IncidentRecord, JobRecord
from tests.conftest import prepare_uploaded_video
from tests.integration.test_phase5_pipeline import shared

pytestmark = pytest.mark.slow

GOLDEN = Path(__file__).resolve().parents[1] / "fixtures" / "real_footage_golden.json"
ZONE = {"name": "Test zone", "polygon": [[0.0, 0.45], [1.0, 0.45], [1.0, 1.0], [0.0, 1.0]],
        "rules": {"alert_on_entry": False, "dwell_threshold_seconds": 3.0}}
TIME_TOLERANCE_SECONDS = 1.0


@pytest.fixture(scope="module")
def clip() -> Path:
    path = os.getenv("MMSS_TEST_CLIP")
    if not path or not Path(path).is_file():
        pytest.skip("set MMSS_TEST_CLIP to a real clip (not committed)")
    return Path(path)


def sha256(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


def one_run(api, db_session, clip: Path) -> dict:
    """Upload the clip, run the real pipeline in-process and return the results."""
    sid = api.post("/api/sessions", json={"name": "Real footage", "camera_id": "SIM-CAM-01"}).json()["session_id"]
    assert api.post(f"/api/sessions/{sid}/video", files={"file": ("c.mp4", clip.read_bytes(), "video/mp4")}).status_code == 201
    prepare_uploaded_video(sid, db_session)
    assert api.put(f"/api/sessions/{sid}/zones", json={"zones": [ZONE]}).status_code == 200
    run_id = api.post(f"/api/sessions/{sid}/analyze", json={"sampling_fps": 5}).json()["run_id"]
    job_id = db_session.execute(select(JobRecord.job_id).where(
        JobRecord.run_id == run_id, JobRecord.type == "analyze_run")).scalar_one()
    status = run_analysis(shared(db_session), run_id, job_id, redaction_factory.build_redactor(), build_bank(),
                          lambda cfg: ByteTrackAdapter(cfg.sampling_fps, cfg.confidence_threshold,
                                                       cfg.track_lost_timeout_seconds))
    events = db_session.execute(select(EventRecord).where(EventRecord.run_id == run_id)
                                .order_by(EventRecord.sequence)).scalars().all()
    incidents = db_session.execute(select(IncidentRecord).where(IncidentRecord.run_id == run_id)
                                   .order_by(IncidentRecord.start_seconds, IncidentRecord.track_id)).scalars().all()
    return {
        "status": status,
        "events": [(e.event_type, round(e.video_timestamp_seconds, 1), e.track_id) for e in events],
        "incidents": [(i.title, i.review_priority, round(i.start_seconds, 1), round(i.end_seconds or 0.0, 1))
                      for i in incidents],
    }


@pytest.fixture()
def real_api(db_client, data_dir):  # pylint: disable=unused-argument
    """The API client with nothing faked: real face model, real detector bank."""
    if not redaction_factory.face_model_available():
        pytest.skip("face model not installed")
    if not (Path(get_settings().models_dir) / "rf-detr-nano.pth").is_file():
        pytest.skip("detector weights not installed")
    return db_client


def test_every_face_visible_in_the_output_image_lies_inside_a_blurred_area(clip):  # pylint: disable=redefined-outer-name
    """
    Guards the Phase 8 finding (width 640 found 3 faces where 1920 found 98). Stored and served frames are at most
    1280 px wide, so a detector run on the UNBLURRED 1280 px version of a frame shows what a viewer could still see.
    Every face it finds must be inside an area the production redactor blurs (padding included). Faces smaller than
    the 8 px detector floor are ignored. The recall target of PRIVACY_REDACTION (95% above 40 px) is a labeled-set
    measurement and is not what this test proves.
    """
    import cv2  # pylint: disable=import-outside-toplevel
    from src.redaction.faces import YuNetFaceDetector  # pylint: disable=import-outside-toplevel
    from src.resources.storage import frame_store  # pylint: disable=import-outside-toplevel
    settings = get_settings()
    if not Path(settings.face_model_path).is_file():
        pytest.skip("face model not installed")
    production = YuNetFaceDetector(settings.face_model_path, score_threshold=settings.redaction_face_score,
                                   inference_width=settings.redaction_inference_width)
    viewer = YuNetFaceDetector(settings.face_model_path, score_threshold=0.5, inference_width=frame_store.MAX_WIDTH)
    pad = settings.redaction_padding
    capture = cv2.VideoCapture(str(clip))
    visible = missed = 0
    for number in (0, 15, 150, 200, 250, 300):
        capture.set(cv2.CAP_PROP_POS_FRAMES, number)
        ok, image = capture.read()
        if not ok:
            continue
        blurred = production.detect(image)
        scale = image.shape[1] / frame_store.MAX_WIDTH
        output = cv2.resize(image, (frame_store.MAX_WIDTH, round(image.shape[0] / scale)), interpolation=cv2.INTER_AREA)
        for box in viewer.detect(output):
            cx, cy = (box.x1 + box.x2) / 2 * scale, (box.y1 + box.y2) / 2 * scale
            visible += 1
            if not any(b.x1 - pad * (b.x2 - b.x1) <= cx <= b.x2 + pad * (b.x2 - b.x1)
                       and b.y1 - pad * (b.y2 - b.y1) <= cy <= b.y2 + pad * (b.y2 - b.y1) for b in blurred):
                missed += 1
    capture.release()
    assert visible > 0
    assert missed == 0, f"{missed} of {visible} faces visible in the output image are not blurred"


def test_real_clip_is_deterministic_and_matches_the_golden_values(real_api, db_session, clip):  # pylint: disable=redefined-outer-name
    first = one_run(real_api, db_session, clip)
    second = one_run(real_api, db_session, clip)
    assert first["status"] == second["status"] == "completed"
    assert first == second  #Same video, same configuration, same weights: identical output (NFR-4)
    times = [t for _, t, _ in first["events"]]
    assert times == sorted(times)
    if os.getenv("MMSS_UPDATE_GOLDEN") == "1":
        GOLDEN.write_text(json.dumps({"clip_sha256": sha256(clip), **first}, indent=1), encoding="utf-8")
        pytest.skip("golden file rewritten")
    golden = json.loads(GOLDEN.read_text(encoding="utf-8"))
    if golden["clip_sha256"] != sha256(clip):
        pytest.skip("the golden values belong to a different clip")
    assert len(first["events"]) == len(golden["events"]) and len(first["incidents"]) == len(golden["incidents"])
    assert sorted(i[1] for i in first["incidents"]) == sorted(i[1] for i in golden["incidents"])  #Priorities exact
    assert sorted(i[0] for i in first["incidents"]) == sorted(i[0] for i in golden["incidents"])
    for got, want in zip(first["events"], golden["events"]):
        assert got[0] == want[0] and abs(got[1] - want[1]) <= TIME_TOLERANCE_SECONDS
    for got, want in zip(first["incidents"], golden["incidents"]):
        assert abs(got[2] - want[2]) <= TIME_TOLERANCE_SECONDS and abs(got[3] - want[3]) <= TIME_TOLERANCE_SECONDS
