"""
#############################################################################
### Video router
###
### @file video_router.py
### @author Sebastian Russo
### @date 2026
#############################################################################

Upload a video, stream it, and get a preview frame (simulator mode). Stub data until
B1.4 to B1.5. Preview frames are redacted once the redactor exists (Phase 2).
"""

#Third-party imports
from fastapi import APIRouter, Depends, File, Query, Request, Response, UploadFile
from fastapi.responses import StreamingResponse
from sqlalchemy import select
from sqlalchemy.orm import Session as DbSession

#Other files imports
from src.api_endpoints.routers.shared import ERROR_RESPONSES, binary_response
from src.models.id_types import SessionId
from src.models.video import Video
from src.resources.db.models import VideoRecord
from src.resources.db.session import get_db
from src.services import frames_service, video_service
from src.utils.limiter import limiter as SlowLimiter
from src.utils.route_config import limit_for, resource_cfg, route_path

"""API ROUTER-----------------------------------------------------------"""
cfg = resource_cfg("video")
router = APIRouter(prefix=cfg["endpoint_prefix"], tags=[cfg["endpoint_tag"]], responses=ERROR_RESPONSES)

#Media types a stored video may be served as (redacted WebM/VP8, or older MP4 uploads)
STREAM_MEDIA_TYPES = ("video/webm", "video/mp4")
FALLBACK_MEDIA_TYPE = "application/octet-stream"


def _stream_media_type(db: DbSession, session_id: str) -> str:
    """The video record's content type, whitelisted; anything else is served as octet-stream."""
    stored = db.execute(select(VideoRecord.content_type).where(VideoRecord.session_id == session_id)).scalar()
    return stored if stored in STREAM_MEDIA_TYPES else FALLBACK_MEDIA_TYPE


def _stream_responses() -> dict:
    """OpenAPI responses of the stream route: one binary 200 body per servable media type."""
    ok = binary_response(STREAM_MEDIA_TYPES[0], "The video file (HTTP Range supported)")
    for media_type in STREAM_MEDIA_TYPES[1:]:
        ok[200]["content"].update(binary_response(media_type, "")[200]["content"])
    return {**ok, 206: {"description": "Partial content"}, 416: {"description": "Range not satisfiable"}}


@router.post(route_path("video", "upload"), response_model=Video, status_code=201)
@SlowLimiter.limit(limit_for("video", "upload"))
def upload_video(
    request: Request, session_id: SessionId, file: UploadFile = File(...), db: DbSession = Depends(get_db),
) -> Video:
    """Upload the video of a session (multipart, field `file`)."""
    declared = request.headers.get("content-length")
    video_service.check_declared_size(int(declared) if declared and declared.isdigit() else None)
    return video_service.upload_video(db, session_id, file.filename, file.content_type, file.file)


@router.get(route_path("video", "stream"), response_class=Response, responses=_stream_responses())
@SlowLimiter.limit(limit_for("video", "stream"))
def stream_video(request: Request, session_id: SessionId, db: DbSession = Depends(get_db)) -> Response:
    """Stream the uploaded video with HTTP Range support."""
    path = video_service.stored_video_path(db, session_id)
    media_type = _stream_media_type(db, session_id)
    size = path.stat().st_size
    range_header = request.headers.get("range")
    if range_header is None:
        return StreamingResponse(
            video_service.iter_file(path, 0, size - 1), media_type=media_type,
            headers={"Accept-Ranges": "bytes", "Content-Length": str(size)},
        )
    parsed = video_service.parse_range(range_header, size)
    if parsed is None:
        return Response(status_code=416, headers={"Content-Range": f"bytes */{size}", "Accept-Ranges": "bytes"})
    start, end = parsed
    return StreamingResponse(
        video_service.iter_file(path, start, end), status_code=206, media_type=media_type,
        headers={
            "Accept-Ranges": "bytes", "Content-Range": f"bytes {start}-{end}/{size}",
            "Content-Length": str(end - start + 1),
        },
    )


@router.get(route_path("video", "preview"), response_class=Response,
            responses=binary_response("image/jpeg", "A redacted JPEG of the nearest frame"))
@SlowLimiter.limit(limit_for("video", "preview"))
def get_preview_frame(
    request: Request, session_id: SessionId, t: float = Query(default=0.0, ge=0),
    db: DbSession = Depends(get_db),
) -> Response:
    """Redacted JPEG of the frame nearest to `t` seconds (faces and plates pixelated)."""
    return Response(content=frames_service.preview_frame(db, session_id, t), media_type="image/jpeg")
