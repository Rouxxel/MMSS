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
from src.resources.db.models.analysis_records import AgentFindingRecord, ReportRecord, ReviewRecord
from src.resources.db.models.result_records import DetectionRecord, EventRecord, IncidentRecord, TrackRecord
from src.resources.db.models.run_job_records import AnalysisRunRecord, FrameRecord, JobRecord
from src.resources.db.models.live_records import LiveFrameRecord, SourceRecord
from src.resources.db.models.verification_alert_records import AlertRecord, VerificationRecord
from src.resources.db.models.video_zone_records import VideoRecord, ZoneRecord

__all__ = [
    "AgentFindingRecord", "AlertRecord", "AnalysisRunRecord", "VerificationRecord", "DetectionRecord", "ReportRecord", "ReviewRecord", "EventRecord", "FrameRecord", "IncidentRecord", "JobRecord",
    "LiveFrameRecord", "SourceRecord", "SessionRecord", "TrackRecord", "VideoRecord", "ZoneRecord",
]
