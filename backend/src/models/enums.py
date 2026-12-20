"""
#############################################################################
### Contract enumerations
###
### @file enums.py
### @author Sebastian Russo
### @date 2026
#############################################################################

Every enumeration of DATA_CONTRACTS.md section 2 and section 5. Values are
lowercase snake_case. Unknown values are rejected by validation. The member order
of ``EventType`` is the tie-break order used when numbering events.
"""

#Native imports
from enum import StrEnum

"""ENUMS-----------------------------------------------------------"""
class SessionStatus(StrEnum):
    CREATED = "created"
    VIDEO_UPLOADED = "video_uploaded"
    READY = "ready"
    PROCESSING = "processing"
    COMPLETED = "completed"
    FAILED = "failed"


class SessionSourceType(StrEnum):
    FILE = "file"
    LIVE = "live"


class RunMode(StrEnum):
    FILE = "file"
    LIVE = "live"


class RunStatus(StrEnum):
    QUEUED = "queued"
    PROCESSING = "processing"
    INVESTIGATING = "investigating"
    COMPLETED = "completed"
    COMPLETED_WITH_ERRORS = "completed_with_errors"
    FAILED = "failed"
    CANCELLED = "cancelled"


class VideoStatus(StrEnum):
    PREPARING = "preparing"
    READY = "ready"
    FAILED = "failed"


class TimestampSource(StrEnum):
    CONTAINER = "container"
    COMPUTED = "computed"


class ObjectGroup(StrEnum):
    PERSON = "person"
    ANIMAL = "animal"
    VEHICLE = "vehicle"
    FIREARM_CANDIDATE = "firearm_candidate"
    BLADED_CANDIDATE = "bladed_candidate"
    BLUNT_CANDIDATE = "blunt_candidate"
    FIRE = "fire"
    SMOKE = "smoke"
    HAZARD_LABEL = "hazard_label"
    HAZARD_HOST = "hazard_host"


class EventType(StrEnum):
    #Declaration order is the tie-break order at equal timestamps. Do not reorder.
    TRACK_STARTED = "track_started"
    CANDIDATE_DETECTED = "candidate_detected"
    ZONE_ENTRY = "zone_entry"
    ZONE_DWELL_THRESHOLD_EXCEEDED = "zone_dwell_threshold_exceeded"
    ZONE_EXIT = "zone_exit"
    CANDIDATE_CLEARED = "candidate_cleared"
    TRACK_ENDED = "track_ended"


EVENT_TYPE_ORDER: dict[EventType, int] = {member: index for index, member in enumerate(EventType)}


class ZoneExitReason(StrEnum):
    LEFT_ZONE = "left_zone"
    TRACK_LOST = "track_lost"
    VIDEO_END = "video_end"


class RuleId(StrEnum):
    RESTRICTED_ENTRY = "restricted_entry"
    PROLONGED_PRESENCE = "prolonged_presence"
    WEAPON_CANDIDATE = "weapon_candidate"
    FIRE_OR_SMOKE = "fire_or_smoke"
    HAZARD_LABEL = "hazard_label"
    ANIMAL_PRESENCE = "animal_presence"


class ReviewPriority(StrEnum):
    LOW = "low"
    MEDIUM = "medium"
    HIGH = "high"


class IncidentStatus(StrEnum):
    OPEN = "open"
    PENDING_ANALYSIS = "pending_analysis"
    ANALYZING = "analyzing"
    AWAITING_HUMAN_REVIEW = "awaiting_human_review"
    ANALYSIS_INCOMPLETE = "analysis_incomplete"
    ACKNOWLEDGED = "acknowledged"
    DISMISSED = "dismissed"


class AgentName(StrEnum):
    VISION_ANALYSIS = "vision_analysis"
    VISUAL_VERIFICATION = "visual_verification"
    BEHAVIOR_ANALYSIS = "behavior_analysis"
    SAFETY_RISK_ASSESSMENT = "safety_risk_assessment"
    INCIDENT_INVESTIGATOR = "incident_investigator"


class AgentStatus(StrEnum):
    COMPLETED = "completed"
    FAILED = "failed"
    SKIPPED = "skipped"


class GenerationMethod(StrEnum):
    DETERMINISTIC = "deterministic"
    LLM = "llm"
    VLM = "vlm"
    TEMPLATE_FALLBACK = "template_fallback"


class RecommendedNextStep(StrEnum):
    HUMAN_REVIEW_RECOMMENDED = "human_review_recommended"
    HUMAN_REVIEW_OPTIONAL = "human_review_optional"
    NO_ACTION_SUGGESTED = "no_action_suggested"


class InterpretationConfidence(StrEnum):
    LOW = "low"
    MEDIUM = "medium"
    HIGH = "high"


class ReviewAction(StrEnum):
    ACKNOWLEDGE = "acknowledge"
    DISMISS = "dismiss"
    ANNOTATE = "annotate"


class DismissReason(StrEnum):
    AUTHORIZED_ACTIVITY = "authorized_activity"
    DETECTION_ERROR = "detection_error"
    TRACKING_ERROR = "tracking_error"
    NOT_RELEVANT = "not_relevant"
    OTHER = "other"


class JobType(StrEnum):
    ANALYZE_RUN = "analyze_run"
    LIVE_RUN = "live_run"
    VERIFY_INCIDENT = "verify_incident"
    INVESTIGATE_INCIDENT = "investigate_incident"
    PREPARE_VIDEO = "prepare_video"


class JobStatus(StrEnum):
    QUEUED = "queued"
    RUNNING = "running"
    SUCCEEDED = "succeeded"
    FAILED = "failed"
    CANCELLED = "cancelled"


class SourceKind(StrEnum):
    RTSP = "rtsp"
    HTTP_MJPEG = "http_mjpeg"
    FILE_LOOP = "file_loop"


class SourceStatus(StrEnum):
    CONNECTING = "connecting"
    ONLINE = "online"
    DEGRADED = "degraded"
    OFFLINE = "offline"


class VerificationMethod(StrEnum):
    CROP_REDETECT = "crop_redetect"
    VLM = "vlm"


class VerificationVerdict(StrEnum):
    CONFIRMED = "confirmed"
    NOT_CONFIRMED = "not_confirmed"
    INCONCLUSIVE = "inconclusive"
    UNAVAILABLE = "unavailable"


class AlertLevel(StrEnum):
    NOTICE = "notice"
    URGENT = "urgent"


class AlertStatus(StrEnum):
    ACTIVE = "active"
    ACKNOWLEDGED = "acknowledged"
    DISMISSED = "dismissed"
