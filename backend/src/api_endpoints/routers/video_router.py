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
from fastapi import APIRouter, File, Query, Request, Response, UploadFile

#Other files imports
from src.api_endpoints.routers.shared import ERROR_RESPONSES, binary_response
from src.models.id_types import SessionId
from src.models.video import Video
from src.services import contract_stubs
from src.utils.limiter import limiter as SlowLimiter
from src.utils.route_config import limit_for, resource_cfg, route_path

"""API ROUTER-----------------------------------------------------------"""
cfg = resource_cfg("video")
router = APIRouter(prefix=cfg["endpoint_prefix"], tags=[cfg["endpoint_tag"]], responses=ERROR_RESPONSES)


@router.post(route_path("video", "upload"), response_model=Video, status_code=201)
@SlowLimiter.limit(limit_for("video", "upload"))
def upload_video(request: Request, session_id: SessionId, file: UploadFile = File(...)) -> Video:
    """Upload the video of a session (multipart, field `file`)."""
    return contract_stubs.video()


@router.get(route_path("video", "stream"), response_class=Response,
            responses={**binary_response("video/mp4", "The video file (HTTP Range supported)"),
                       206: {"description": "Partial content"}, 416: {"description": "Range not satisfiable"}})
@SlowLimiter.limit(limit_for("video", "stream"))
def stream_video(request: Request, session_id: SessionId) -> Response:
    """Stream the uploaded video with HTTP Range support."""
    return Response(content=b"", media_type="video/mp4", headers={"Accept-Ranges": "bytes"})


@router.get(route_path("video", "preview"), response_class=Response,
            responses=binary_response("image/jpeg", "A redacted JPEG of the nearest frame"))
@SlowLimiter.limit(limit_for("video", "preview"))
def get_preview_frame(request: Request, session_id: SessionId, t: float = Query(default=0.0, ge=0)) -> Response:
    """JPEG of the frame nearest to `t` seconds."""
    #PHASE 0 PLACEHOLDER: a flat gray image that is not derived from any video, so nothing
    #private can leak. B2.14 must replace this with a frame that came from the redactor
    #(RedactedFrame + require_redacted). Do not decode and return raw frames here.
    return Response(content=contract_stubs.TINY_JPEG, media_type="image/jpeg")
