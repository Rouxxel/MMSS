"""
#############################################################################
### Video contract
###
### @file video.py
### @author Sebastian Russo
### @date 2026
#############################################################################

Metadata of an uploaded video (simulator mode). ``original_filename`` is
metadata only and is never used to build a path. ``status`` tracks the redacted
transcode that replaces the original upload; ``preparation_error`` is a fixed
failure label (never exception text) and is null unless ``status`` is ``failed``.
"""

#Third-party imports
from pydantic import AwareDatetime, Field

#Other files imports
from src.models.base import MmssModel, SchemaVersion
from src.models.enums import TimestampSource, VideoStatus
from src.models.id_types import SessionId, VideoId

"""VIDEO MODEL-----------------------------------------------------------"""
class Video(MmssModel):
    schema_version: SchemaVersion = "1.0"
    video_id: VideoId
    session_id: SessionId
    original_filename: str = Field(max_length=255)
    content_type: str
    size_bytes: int = Field(ge=0)
    duration_seconds: float = Field(gt=0)
    frame_count: int = Field(gt=0)
    fps: float = Field(gt=0)
    width: int = Field(gt=0)
    height: int = Field(gt=0)
    codec: str
    timestamp_source: TimestampSource
    uploaded_at: AwareDatetime
    status: VideoStatus = VideoStatus.READY
    preparation_error: str | None = Field(default=None, max_length=200)
