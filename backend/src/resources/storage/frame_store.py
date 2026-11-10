"""
#############################################################################
### Frame store, evidence and crop writers
###
### @file frame_store.py
### @author Sebastian Russo
### @date 2026
#############################################################################

Everything that writes or serves image bytes goes through this module, and every
function here requires a `RedactedFrame` (checked at runtime with
`require_redacted`). Raw arrays are rejected with TypeError. JPEGs are at most
1280 px wide, quality 80.
"""

#Native imports
from pathlib import Path
from typing import Optional

#Third-party imports
import cv2
import numpy as np

#Other files imports
from src.redaction.types import PixelBox, RedactedFrame, require_redacted
from src.resources.storage import files
from src.utils.secure_file_io import read_bytes, write_bytes

MAX_WIDTH = 1280
JPEG_QUALITY = 80


def frame_path(session_id: str, run_id: str, frame_number: int) -> Path:
    """sessions/{sid}/runs/{rid}/frames/{n}.jpg"""
    files.require_safe_id(run_id)
    return files._confined(  # pylint: disable=protected-access
        files.session_dir(session_id) / "runs" / run_id / "frames" / f"{int(frame_number)}.jpg"
    )


def evidence_path(session_id: str, run_id: str, frame_number: int, track_id: int) -> Path:
    """sessions/{sid}/runs/{rid}/evidence/{n}_{track}.jpg"""
    files.require_safe_id(run_id)
    return files._confined(  # pylint: disable=protected-access
        files.session_dir(session_id) / "runs" / run_id / "evidence" / f"{int(frame_number)}_{int(track_id)}.jpg"
    )


def encode_jpeg(frame: RedactedFrame) -> bytes:
    """JPEG bytes of a redacted frame, downscaled to at most 1280 px wide."""
    redacted = require_redacted(frame)
    image = redacted.image
    height, width = image.shape[:2]
    if width > MAX_WIDTH:
        image = cv2.resize(image, (MAX_WIDTH, round(height * MAX_WIDTH / width)), interpolation=cv2.INTER_AREA)
    ok, buffer = cv2.imencode(".jpg", image, [cv2.IMWRITE_JPEG_QUALITY, JPEG_QUALITY])
    if not ok:
        raise RuntimeError("JPEG encoding failed")
    return buffer.tobytes()


def save_frame(session_id: str, run_id: str, frame: RedactedFrame) -> Path:
    """Store a sampled redacted frame."""
    redacted = require_redacted(frame)
    path = frame_path(session_id, run_id, redacted.frame_number)
    write_bytes(path, encode_jpeg(redacted))
    return path


def read_frame(session_id: str, run_id: str, frame_number: int) -> Optional[bytes]:
    """Stored frame bytes, or None when the file does not exist."""
    path = frame_path(session_id, run_id, frame_number)
    return read_bytes(path) if path.is_file() else None


def write_evidence(session_id: str, run_id: str, frame: RedactedFrame, track_id: int,
                   box: Optional[PixelBox] = None,
                   zone_polygon: Optional[list[tuple[float, float]]] = None) -> Path:
    """Store an evidence image: the redacted frame with the tracked box drawn on a copy."""
    redacted = require_redacted(frame)
    annotated = redacted.image.copy()
    if zone_polygon:
        height, width = annotated.shape[:2]
        points = np.array([[round(x * width), round(y * height)] for x, y in zone_polygon], dtype=np.int32)
        cv2.polylines(annotated, [points], True, (255, 160, 0), 2)
    if box is not None:
        cv2.rectangle(annotated, (int(box.x1), int(box.y1)), (int(box.x2), int(box.y2)), (0, 215, 255), 2)
    ok, buffer = cv2.imencode(".jpg", annotated, [cv2.IMWRITE_JPEG_QUALITY, JPEG_QUALITY])
    if not ok:
        raise RuntimeError("JPEG encoding failed")
    path = evidence_path(session_id, run_id, redacted.frame_number, track_id)
    write_bytes(path, buffer.tobytes())
    return path


def crop_jpeg(frame: RedactedFrame, box: PixelBox) -> bytes:
    """JPEG bytes of a crop of a redacted frame (for verification in later phases)."""
    redacted = require_redacted(frame)
    height, width = redacted.image.shape[:2]
    x1, y1 = max(0, int(box.x1)), max(0, int(box.y1))
    x2, y2 = min(width, int(box.x2)), min(height, int(box.y2))
    if x2 <= x1 or y2 <= y1:
        raise ValueError("empty crop")
    ok, buffer = cv2.imencode(".jpg", redacted.image[y1:y2, x1:x2], [cv2.IMWRITE_JPEG_QUALITY, JPEG_QUALITY])
    if not ok:
        raise RuntimeError("JPEG encoding failed")
    return buffer.tobytes()


def crop_image(frame: RedactedFrame, box: PixelBox, padding: float = 0.5) -> np.ndarray:
    """In-memory crop (a copy) of a redacted frame around ``box``, padded and clipped. Never written to disk."""
    redacted = require_redacted(frame)
    height, width = redacted.image.shape[:2]
    pad_x, pad_y = (box.x2 - box.x1) * padding, (box.y2 - box.y1) * padding
    x1, y1 = max(0, int(box.x1 - pad_x)), max(0, int(box.y1 - pad_y))
    x2, y2 = min(width, int(box.x2 + pad_x)), min(height, int(box.y2 + pad_y))
    if x2 <= x1 or y2 <= y1:
        raise ValueError("empty crop")
    return redacted.image[y1:y2, x1:x2].copy()


def data_url(frame: RedactedFrame, max_side: int = 512) -> str:
    """JPEG data URL of a redacted image, long side at most ``max_side``. Only for the vision client."""
    import base64  # pylint: disable=import-outside-toplevel
    redacted = require_redacted(frame)
    image = redacted.image
    height, width = image.shape[:2]
    scale = min(1.0, max_side / float(max(height, width)))
    if scale < 1.0:
        image = cv2.resize(image, (max(1, round(width * scale)), max(1, round(height * scale))),
                           interpolation=cv2.INTER_AREA)
    ok, buffer = cv2.imencode(".jpg", image, [cv2.IMWRITE_JPEG_QUALITY, JPEG_QUALITY])
    if not ok:
        raise RuntimeError("JPEG encoding failed")
    return "data:image/jpeg;base64," + base64.b64encode(buffer.tobytes()).decode("ascii")


def encode_live_view(frame: RedactedFrame, boxes: list[tuple[PixelBox, str]],
                     zone_polygons: list[list[tuple[float, float]]]) -> bytes:
    """JPEG of a redacted frame with boxes, class labels and zones drawn on a copy (live view). Never written to disk."""
    redacted = require_redacted(frame)
    annotated = redacted.image.copy()
    height, width = annotated.shape[:2]
    for polygon in zone_polygons:
        points = np.array([[round(x * width), round(y * height)] for x, y in polygon], dtype=np.int32)
        cv2.polylines(annotated, [points], True, (255, 160, 0), 2)
    for box, label in boxes:
        cv2.rectangle(annotated, (int(box.x1), int(box.y1)), (int(box.x2), int(box.y2)), (0, 215, 255), 2)
        cv2.putText(annotated, label[:40], (int(box.x1), max(12, int(box.y1) - 4)), cv2.FONT_HERSHEY_SIMPLEX, 0.5,
                    (0, 215, 255), 1, cv2.LINE_AA)
    return encode_jpeg(load_view(annotated, redacted))


def load_view(image: np.ndarray, source: RedactedFrame) -> RedactedFrame:
    """Wrap an annotated copy of a redacted frame for encoding (the pixels are already redacted)."""
    from src.redaction.redactor import load_stored_frame  # pylint: disable=import-outside-toplevel
    return load_stored_frame(image, source.frame_number, source.timestamp_seconds)
