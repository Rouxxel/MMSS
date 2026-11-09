"""
#############################################################################
### ORM models package
###
### @file __init__.py
### @author Sebastian Russo
### @date 2026
#############################################################################

Importing this package registers every ORM model on ``Base.metadata`` so Alembic
can see them.
"""

#Other files imports
from src.resources.db.models.session_record import SessionRecord
from src.resources.db.models.run_job_records import AnalysisRunRecord, FrameRecord, JobRecord
from src.resources.db.models.video_zone_records import VideoRecord, ZoneRecord

__all__ = ["AnalysisRunRecord", "FrameRecord", "JobRecord", "SessionRecord", "VideoRecord", "ZoneRecord"]
