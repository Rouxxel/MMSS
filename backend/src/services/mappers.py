"""
#############################################################################
### ORM to API mappers
###
### @file mappers.py
### @author Sebastian Russo
### @date 2026
#############################################################################

Small functions that turn ORM rows into the Pydantic contract models.
"""

#Other files imports
from src.models.video import Video
from src.models.zone import Zone, ZoneRules
from src.resources.db.models import VideoRecord, ZoneRecord


def to_video(rec: VideoRecord) -> Video:
    """VideoRecord to Video."""
    return Video(
        video_id=rec.video_id, session_id=rec.session_id, original_filename=rec.original_filename,
        content_type=rec.content_type, size_bytes=rec.size_bytes, duration_seconds=rec.duration_seconds,
        frame_count=rec.frame_count, fps=rec.fps, width=rec.width, height=rec.height, codec=rec.codec,
        timestamp_source=rec.timestamp_source, uploaded_at=rec.uploaded_at,
        status=rec.status, preparation_error=rec.preparation_error,
    )


def to_zone(rec: ZoneRecord) -> Zone:
    """ZoneRecord to Zone."""
    return Zone(
        zone_id=rec.zone_id, session_id=rec.session_id, name=rec.name,
        polygon=[tuple(p) for p in rec.polygon], rules=ZoneRules.model_validate(rec.rules),
    )
