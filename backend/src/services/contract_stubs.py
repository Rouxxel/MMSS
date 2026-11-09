"""
#############################################################################
### Contract stub data
###
### @file contract_stubs.py
### @author Sebastian Russo
### @date 2026
#############################################################################

Valid stub objects for every contract, based on the warehouse demo. The stub
routers (sources, live, alerts, auth) return them until their phases, and tests use them to
check the contracts. Real services replace them phase by phase. Tests reuse the same
builders, so the stubs and the contracts cannot drift apart.
"""

#Native imports
from datetime import datetime, timezone

#Other files imports
from src.models.alert import Alert, AlertChannel
from src.models.common import BoundingBox, FrameRef, Generation, VideoSize
from src.models.detection import AttachedTo, DetectionFrame, DetectionItem, DetectionsResponse
from src.models.enums import (
    AgentName, AgentStatus, AlertLevel, AlertStatus, DismissReason, EventType, GenerationMethod,
    IncidentStatus, InterpretationConfidence, ObjectGroup, RecommendedNextStep, ReviewAction,
    ReviewPriority, RuleId, RunMode, RunStatus, SessionSourceType, SessionStatus, SourceKind,
    SourceStatus, TimestampSource, VerificationMethod, VerificationVerdict,
)
from src.models.event import Event
from src.models.finding import AgentFinding, Interpretation, Observation
from src.models.incident import Incident, IncidentSummary, RuleTriggered
from src.models.report import (
    EvidenceItem, IncidentReport, ReportFindingRef, ReportRule, ReportSession, ReportSummary,
    TimelineEntry,
)
from src.models.review import Review
from src.models.run import (
    AlertsConfig, AnalysisRun, DetectorBankEntry, RedactionConfig, RedactionStats, RunConfig,
    RunCounts, RunProgress, RunStatusResponse, VerificationConfig,
)
from src.models.session import Session, SessionSummary
from src.models.source import Source, SourceAuthorization
from src.models.system import (
    ActivityItem, DetectorInfo, LiveCounts, LiveSourceHealth, LiveStatus, ScenarioPreset, Stats,
    SystemDefaults, SystemInfo, SystemLimits, SystemRedaction,
)
from src.models.verification import Verification
from src.models.video import Video
from src.models.zone import Zone, ZoneInput, ZoneRules

"""HELPERS-----------------------------------------------------------"""
NOW = datetime(2026, 11, 10, 10, 3, 20, tzinfo=timezone.utc)
_ALPHABET = "0123456789ABCDEFGHJKMNPQRSTVWXYZ"
_BODY = "01JC8Z4Q6V3X9T2N8K5M7R1P0"  #25 characters, the last one varies


def sid(prefix: str, n: int = 0) -> str:
    """Deterministic, valid ID for stub objects, for instance ``sid('ses')``."""
    return f"{prefix}_{_BODY}{_ALPHABET[n % 32]}"


SESSION_ID = sid("ses")
RUN_ID = sid("run")
INCIDENT_ID = sid("inc")
CANDIDATE_INCIDENT_ID = sid("inc", 1)
ZONE_ID = sid("zon")
SOURCE_ID = sid("src")
TRACK_ID = 17
CAMERA_ID = "SIM-CAM-01"
POLYGON = [(0.52, 0.41), (0.88, 0.40), (0.93, 0.95), (0.49, 0.97)]


def _box(x1: float, y1: float, x2: float, y2: float) -> BoundingBox:
    return BoundingBox(x1=x1, y1=y1, x2=x2, y2=y2)


def _frame(n: int) -> FrameRef:
    return FrameRef(run_id=RUN_ID, frame_number=n)


"""SESSIONS, VIDEO, ZONES-----------------------------------------------------------"""
def zone_input() -> ZoneInput:
    return ZoneInput(
        name="Restricted equipment area", polygon=POLYGON,
        rules=ZoneRules(alert_on_entry=False, dwell_threshold_seconds=30.0),
    )


def zone() -> Zone:
    return Zone(
        zone_id=ZONE_ID, session_id=SESSION_ID, name="Restricted equipment area",
        polygon=POLYGON, rules=ZoneRules(alert_on_entry=False, dwell_threshold_seconds=30.0),
    )


def video() -> Video:
    return Video(
        video_id=sid("vid"), session_id=SESSION_ID, original_filename="warehouse_demo.mp4",
        content_type="video/mp4", size_bytes=48_211_234, duration_seconds=75.04,
        frame_count=2251, fps=30.0, width=1920, height=1080, codec="h264",
        timestamp_source=TimestampSource.CONTAINER, uploaded_at=NOW,
    )


def session() -> Session:
    return Session(
        name="Warehouse simulation", camera_id=CAMERA_ID, location="Warehouse equipment area",
        session_id=SESSION_ID, status=SessionStatus.COMPLETED,
        source_type=SessionSourceType.FILE, latest_run_id=RUN_ID,
        created_at=NOW, updated_at=NOW,
    )


def session_summary() -> SessionSummary:
    return SessionSummary(**session().model_dump(), incident_count=2, awaiting_review_count=1)


"""RUNS-----------------------------------------------------------"""
def run_config() -> RunConfig:
    return RunConfig(
        sampling_fps=5.0, confidence_threshold=0.4, thresholds={"firearm_candidate": 0.55},
        entry_confirm_frames=2, exit_confirm_frames=2, track_lost_timeout_seconds=2.0,
        confirm_k=3, confirm_m=5, clear_after_seconds=3.0, zones=[zone()],
        detector_bank=[
            DetectorBankEntry(name="general", model="rfdetr-nano",
                              groups=[ObjectGroup.PERSON, ObjectGroup.ANIMAL, ObjectGroup.VEHICLE],
                              every_n_frames=1, weights_sha256="9f2c" + "0" * 60),
            DetectorBankEntry(name="signs", model="rfdetr-signs-v1",
                              groups=[ObjectGroup.HAZARD_LABEL, ObjectGroup.HAZARD_HOST],
                              every_n_frames=25),
        ],
        tracker="bytetrack", pipeline_version="0.1.0",
        redaction=RedactionConfig(face_model="yunet", plate_mode="fallback", padding=0.25, hold_frames=3),
        verification=VerificationConfig(crop_redetect=True, vlm_enabled=False),
        alerts=AlertsConfig(min_priority=ReviewPriority.MEDIUM, webhook_enabled=False),
        llm_enabled=False,
    )


def run() -> AnalysisRun:
    return AnalysisRun(
        run_id=RUN_ID, session_id=SESSION_ID, mode=RunMode.FILE, status=RunStatus.COMPLETED,
        config=run_config(),
        progress=RunProgress(frames_total=376, frames_processed=376, frames_failed=0, percent=100.0),
        counts=RunCounts(detections=1512, events=6, incidents=1),
        redaction_stats=redaction_stats(), started_at=NOW, finished_at=NOW,
    )


def redaction_stats() -> RedactionStats:
    return RedactionStats(frames_redacted=376, frames_dropped=0, faces_blurred=412, plates_blurred=0)


def run_status() -> RunStatusResponse:
    return RunStatusResponse(
        run_id=RUN_ID, status=RunStatus.PROCESSING, mode=RunMode.FILE,
        progress=RunProgress(frames_total=376, frames_processed=140, frames_failed=0, percent=37.2),
        current_video_timestamp_seconds=28.0,
        counts=RunCounts(detections=512, events=3, incidents=0),
        incidents_pending_analysis=0, redaction=redaction_stats(),
    )


"""DETECTIONS AND EVENTS-----------------------------------------------------------"""
def detections_response() -> DetectionsResponse:
    person = DetectionItem(
        object_group=ObjectGroup.PERSON, class_name="person", confidence=0.94,
        bounding_box=_box(120, 80, 260, 420), track_id=TRACK_ID, source_detector="general",
    )
    label = DetectionItem(
        object_group=ObjectGroup.HAZARD_LABEL, class_name="radioactive", confidence=0.81,
        bounding_box=_box(1180, 300, 1260, 380), source_detector="signs",
        attached_to=AttachedTo(class_name="drum", confidence=0.77, bounding_box=_box(1100, 260, 1340, 700)),
    )
    return DetectionsResponse(
        run_id=RUN_ID, sampling_fps=5.0, video=VideoSize(width=1920, height=1080),
        frames=[
            DetectionFrame(frame_number=0, video_timestamp_seconds=0.0, detections=[]),
            DetectionFrame(frame_number=6, video_timestamp_seconds=0.2, detections=[person, label]),
        ],
    )


def _event(n: int, event_type: EventType, ts: float, frame: int, attrs: dict | None = None,
           in_zone: bool = False) -> Event:
    return Event(
        event_id=sid("evt", n), run_id=RUN_ID, session_id=SESSION_ID, camera_id=CAMERA_ID,
        sequence=n + 1, event_type=event_type, video_timestamp_seconds=ts, frame_number=frame,
        track_id=TRACK_ID, object_type=ObjectGroup.PERSON, class_name="person",
        zone_id=ZONE_ID if in_zone else None, confidence=0.94, attributes=attrs or {},
        evidence_frames=[_frame(frame)],
    )


def events() -> list[Event]:
    return [
        _event(0, EventType.TRACK_STARTED, 12.0, 360),
        _event(1, EventType.ZONE_ENTRY, 19.0, 570, in_zone=True),
        _event(2, EventType.ZONE_DWELL_THRESHOLD_EXCEEDED, 49.0, 1470,
               {"threshold_seconds": 30.0, "dwell_seconds": 30.0, "entry_event_id": sid("evt", 1)}, True),
        _event(3, EventType.ZONE_EXIT, 62.0, 1860,
               {"reason": "left_zone", "dwell_seconds": 43.0, "entry_event_id": sid("evt", 1)}, True),
        _event(4, EventType.TRACK_ENDED, 70.0, 2100, {"reason": "track_lost"}),
    ]


"""INCIDENTS, FINDINGS, VERIFICATION, ALERTS, REVIEWS-----------------------------------------------------------"""
def incident() -> Incident:
    return Incident(
        incident_id=INCIDENT_ID, run_id=RUN_ID, session_id=SESSION_ID, camera_id=CAMERA_ID,
        title="Prolonged presence in Restricted equipment area",
        rules_triggered=[RuleTriggered(
            rule_id=RuleId.PROLONGED_PRESENCE, zone_id=ZONE_ID, zone_name="Restricted equipment area",
            threshold_seconds=30.0, measured_seconds=43.0,
        )],
        track_id=TRACK_ID, zone_id=ZONE_ID, start_seconds=19.0, end_seconds=62.0,
        status=IncidentStatus.AWAITING_HUMAN_REVIEW, review_priority=ReviewPriority.MEDIUM,
        priority_provisional=False,
        event_ids=[sid("evt", 1), sid("evt", 2), sid("evt", 3)],
        summary=("Anonymous track #17 entered Restricted equipment area at 00:19.0 and remained "
                 "for 43.0 s, exceeding the configured 30 s threshold."),
        summary_provenance=GenerationMethod.TEMPLATE_FALLBACK,
        uncertainties=["The video does not establish whether the person was authorized to be in the area."],
        evidence_frames=[_frame(570), _frame(1470), _frame(1860)],
        alert_id=sid("alr"), created_at=NOW, updated_at=NOW,
    )


def candidate_incident() -> Incident:
    return Incident(
        incident_id=CANDIDATE_INCIDENT_ID, run_id=RUN_ID, session_id=SESSION_ID, camera_id=CAMERA_ID,
        title="Possible firearm-like object",
        rules_triggered=[RuleTriggered(
            rule_id=RuleId.WEAPON_CANDIDATE, object_group=ObjectGroup.FIREARM_CANDIDATE,
            class_name="handgun", peak_confidence=0.71, confirmations=4,
        )],
        track_id=3, start_seconds=19.0, status=IncidentStatus.OPEN,
        review_priority=ReviewPriority.MEDIUM, event_ids=[sid("evt", 10)],
        uncertainties=["Automated detection of this object class is unreliable at this distance. "
                       "The video does not establish what the object is."],
        evidence_frames=[_frame(570)], verification_id=sid("ver"), alert_id=sid("alr", 1),
        created_at=NOW, updated_at=NOW,
    )


def incident_summaries() -> list[IncidentSummary]:
    return [
        IncidentSummary(
            incident_id=INCIDENT_ID, session_id=SESSION_ID, session_name="Warehouse simulation",
            camera_id=CAMERA_ID, title=incident().title, review_priority=ReviewPriority.MEDIUM,
            status=IncidentStatus.AWAITING_HUMAN_REVIEW, start_seconds=19.0, end_seconds=62.0,
            short_explanation="Anonymous track #17 entered Restricted equipment area at 00:19.0.",
            created_at=NOW,
        ),
    ]


def _gen(method: GenerationMethod = GenerationMethod.DETERMINISTIC) -> Generation:
    return Generation(method=method, prompt_version=None if method == GenerationMethod.DETERMINISTIC else "behavior-v1")


def findings() -> list[AgentFinding]:
    entry, dwell, exit_ = sid("evt", 1), sid("evt", 2), sid("evt", 3)
    base = dict(incident_id=INCIDENT_ID, agent_version="0.1.0", status=AgentStatus.COMPLETED,
                input_event_ids=[entry, dwell, exit_], created_at=NOW)
    return [
        AgentFinding(finding_id=sid("fnd", 0), agent_name=AgentName.VISION_ANALYSIS,
                     uncertainties=["Track was observed in 98% of sampled frames during the stay."],
                     output={"coverage": 0.98, "evidence_quality": "good"}, generation=_gen(), **base),
        AgentFinding(finding_id=sid("fnd", 1), agent_name=AgentName.BEHAVIOR_ANALYSIS,
                     observations=[Observation(text="Track #17 entered the zone at 00:19.0 and exited at 01:02.0.",
                                               event_ids=[entry, exit_])],
                     interpretations=[Interpretation(
                         text="The sequence matches the configured prolonged presence pattern.",
                         basis_event_ids=[entry, dwell], confidence=InterpretationConfidence.HIGH)],
                     output={"pattern_matched": True, "rule_id": "prolonged_presence", "excess_seconds": 13.0},
                     generation=_gen(GenerationMethod.TEMPLATE_FALLBACK), **base),
        AgentFinding(finding_id=sid("fnd", 2), agent_name=AgentName.SAFETY_RISK_ASSESSMENT,
                     recommended_next_step=RecommendedNextStep.HUMAN_REVIEW_RECOMMENDED,
                     output={"review_priority": "medium", "policy_id": "P-2", "policy_version": "policy-v2"},
                     generation=_gen(), **base),
    ]


def verification() -> Verification:
    return Verification(
        verification_id=sid("ver"), incident_id=CANDIDATE_INCIDENT_ID, method=VerificationMethod.VLM,
        model="stub-vision-model", verdict=VerificationVerdict.INCONCLUSIVE,
        confidence=InterpretationConfidence.LOW,
        object_description="A dark elongated object near the lower edge of the box.",
        visible_evidence=["Elongated shape about 30 cm long"],
        alternative_explanations=["Hand tool", "Umbrella handle"], evidence_frames=[_frame(570)],
        generation=Generation(method=GenerationMethod.VLM, model="stub-vision-model",
                              prompt_version="verify-v1", latency_ms=3120),
        created_at=NOW,
    )


def alert() -> Alert:
    return Alert(
        alert_id=sid("alr", 1), incident_id=CANDIDATE_INCIDENT_ID, level=AlertLevel.NOTICE,
        status=AlertStatus.ACTIVE,
        message=("Review recommended: possible firearm-like object at SIM-CAM-01, 00:19.0. "
                 "Automated check: inconclusive."),
        channels=[AlertChannel(channel="in_app", delivered=True, at=NOW),
                  AlertChannel(channel="webhook", delivered=False, error="not configured")],
        created_at=NOW, updated_at=NOW,
    )


def review() -> Review:
    return Review(
        review_id=sid("rev"), incident_id=INCIDENT_ID, action=ReviewAction.DISMISS,
        dismiss_reason=DismissReason.AUTHORIZED_ACTIVITY, note="Scheduled inspection.",
        reviewer_name="Demo operator", created_at=NOW,
    )


def report() -> IncidentReport:
    entry, dwell, exit_ = sid("evt", 1), sid("evt", 2), sid("evt", 3)
    return IncidentReport(
        report_id=sid("rpt"), incident_id=INCIDENT_ID, generated_at=NOW, title=incident().title,
        session=ReportSession(name="Warehouse simulation", camera_id=CAMERA_ID, location="Warehouse equipment area"),
        review_priority=ReviewPriority.MEDIUM,
        priority_basis="Policy P-2: dwell exceeded the threshold by less than 2x.",
        summary=ReportSummary(text=incident().summary or "", provenance=GenerationMethod.TEMPLATE_FALLBACK),
        timeline=[
            TimelineEntry(video_timestamp_seconds=19.0, display_time="00:19.0", event_id=entry,
                          description="Track #17 entered Restricted equipment area."),
            TimelineEntry(video_timestamp_seconds=49.0, display_time="00:49.0", event_id=dwell,
                          description="Track #17 remained in the zone beyond the 30 s threshold."),
            TimelineEntry(video_timestamp_seconds=62.0, display_time="01:02.0", event_id=exit_,
                          description="Track #17 left Restricted equipment area after 43.0 s."),
        ],
        rules_triggered=[ReportRule(rule_id=RuleId.PROLONGED_PRESENCE, zone_name="Restricted equipment area",
                                    threshold_seconds=30.0, measured_seconds=43.0)],
        evidence=[EvidenceItem(run_id=RUN_ID, frame_number=570, video_timestamp_seconds=19.0, caption="Zone entry"),
                  EvidenceItem(run_id=RUN_ID, frame_number=1470, video_timestamp_seconds=49.0, caption="Threshold exceeded"),
                  EvidenceItem(run_id=RUN_ID, frame_number=1860, video_timestamp_seconds=62.0, caption="Zone exit")],
        agent_findings=[ReportFindingRef(agent_name=AgentName.VISION_ANALYSIS, finding_id=sid("fnd", 0))],
        uncertainties=incident().uncertainties, human_review=[],
    )


"""SOURCES, SYSTEM, STATS, LIVE-----------------------------------------------------------"""
def source() -> Source:
    return Source(
        source_id=SOURCE_ID, name="Loading dock camera", kind=SourceKind.RTSP,
        url_masked="rtsp://***@192.168.1.20:554/stream1", has_credentials=True,
        authorization=SourceAuthorization(confirmed=True, confirmed_by="Demo operator", confirmed_at=NOW),
        status=SourceStatus.ONLINE, last_frame_age_seconds=0.4, created_at=NOW,
    )


def detectors() -> list[DetectorInfo]:
    return [
        DetectorInfo(name="general", groups=[ObjectGroup.PERSON, ObjectGroup.ANIMAL, ObjectGroup.VEHICLE],
                     model="rfdetr-nano", available=True, every_n_frames=1),
        DetectorInfo(name="weapons", groups=[ObjectGroup.FIREARM_CANDIDATE, ObjectGroup.BLADED_CANDIDATE,
                                             ObjectGroup.BLUNT_CANDIDATE],
                     model="rfdetr-weapons-v1", available=False, reason="weights not installed",
                     every_n_frames=1),
    ]


def system_info() -> SystemInfo:
    return SystemInfo(
        version="0.1.0", tracker="bytetrack", detectors=detectors(), llm_enabled=False, vlm_enabled=False,
        live_enabled=False, redaction=SystemRedaction(face_model="yunet", plate_mode="fallback"),
        webhook_configured=False, retention_days=7, policy_version="policy-v2",
        defaults=SystemDefaults(sampling_fps=5.0, confidence_threshold=0.4),
        limits=SystemLimits(max_upload_mb=500, max_video_seconds=600),
    )


def stats() -> Stats:
    return Stats(
        sessions=4, videos_processed=6, events=41, incidents_awaiting_review=2, active_runs=1,
        live_runs=0, active_alerts=1,
        recent_activity=[ActivityItem(type="incident_created", incident_id=INCIDENT_ID, at=NOW)],
    )


def scenarios() -> list[ScenarioPreset]:
    return [ScenarioPreset(
        scenario_id="warehouse-demo", name="Warehouse: restricted equipment area",
        description="Prolonged presence in a restricted equipment area.", zones=[zone_input()],
    )]


def live_status() -> LiveStatus:
    return LiveStatus(
        run_id=RUN_ID,
        source=LiveSourceHealth(source_id=SOURCE_ID, status=SourceStatus.ONLINE, last_frame_age_seconds=0.4),
        elapsed_seconds=612.4, fps=4.8, dropped_frames=12, redaction=redaction_stats(),
        counts=LiveCounts(detections=4021, events=17, incidents=2, active_alerts=1), last_sequence=17,
    )


#One JPEG pixel, used by image stubs until the real pipeline serves frames
TINY_JPEG = bytes.fromhex(
    "ffd8ffe000104a46494600010100000100010000ffdb004300080606070605080707070909080a0c140d0c0b0b0c1912130f"
    "141d1a1f1e1d1a1c1c20242e2720222c231c1c2837292c30313434341f27393d38323c2e333432ffc0000b08000100010101"
    "1100ffc4001f0000010501010101010100000000000000000102030405060708090a0bffc400b5100002010303020403050504"
    "040000017d01020300041105122131410613516107227114328191a1082342b1c11552d1f02433627282090a161718191a2526"
    "2728292a3435363738393a434445464748494a535455565758595a636465666768696a737475767778797a838485868788898a"
    "92939495969798999aa2a3a4a5a6a7a8a9aab2b3b4b5b6b7b8b9bac2c3c4c5c6c7c8c9cad2d3d4d5d6d7d8d9dae1e2e3e4e5e6"
    "e7e8e9eaf1f2f3f4f5f6f7f8f9faffda0008010100003f00fbfcffd9"
)
