"""
#############################################################################
### Orchestrator
###
### @file orchestrator.py
### @author Sebastian Russo
### @date 2026
#############################################################################

Deterministic Python (not a model) that runs the four agents in order for one incident:
Vision, Behavior, Risk, Investigator. One transaction per step, so partial progress
survives a crash. Step failures never delete earlier results. The incident ends in
`awaiting_human_review` (all steps completed) or `analysis_incomplete`; nothing here ever
acknowledges or dismisses an incident.
"""

#Native imports
import time
from datetime import datetime, timezone
from typing import Optional

#Third-party imports
from sqlalchemy import delete, select, update
from sqlalchemy.orm import Session as DbSession

from src.agents import behavior, investigator, risk, vision
from src.agents.candidates import CANDIDATE_RULES
from src.investigation.report import build_report
from src.llm.client import LLMClient
from src.models.common import FrameRef
from src.models.enums import AgentStatus, GenerationMethod
from src.models.finding import AgentFinding
from src.models.incident import RuleTriggered
from src.models.report import ReportFindingRef, ReportSession
from src.orchestration import builders
from src.orchestration.run_state import finalize_run_if_done
from src.resources.db.models import AgentFindingRecord, IncidentRecord, JobRecord, ReportRecord, VerificationRecord
from src.services import alerts_service, frames_service, results_service
from src.utils.custom_logger import log_handler
from src.utils.ids import new_id

AGENT_VERSIONS = {"vision_analysis": vision.VERSION, "behavior_analysis": behavior.VERSION,
                  "safety_risk_assessment": risk.VERSION, "incident_investigator": investigator.VERSION}
STEPS = {"visual_verification": 0, "vision_analysis": 1, "behavior_analysis": 2, "safety_risk_assessment": 3, "incident_investigator": 4}


def _store(db: DbSession, finding: AgentFinding) -> None:
    """One transaction per step."""
    db.add(AgentFindingRecord(
        finding_id=finding.finding_id, incident_id=finding.incident_id, step=STEPS[finding.agent_name.value],
        agent_name=finding.agent_name.value, agent_version=finding.agent_version, status=finding.status.value,
        body=finding.model_dump(mode="json"),
    ))
    db.commit()


def _already_done(db: DbSession, incident_id: str) -> bool:
    rows = db.execute(select(AgentFindingRecord.agent_name, AgentFindingRecord.agent_version)
                      .where(AgentFindingRecord.incident_id == incident_id)).all()
    return set(AGENT_VERSIONS.items()) <= set(rows)  #The verification finding may also be stored


VERIFY_WAIT_SECONDS = 90.0  #A verify job that is running
VERIFY_QUEUED_GRACE_SECONDS = 15.0  #A verify job nobody has claimed yet (tests set this to 0)


def _wait_for_verification(db: DbSession, incident_id: str) -> None:
    """A candidate's verdict feeds its priority, so wait (bounded) while its verify job is queued or running."""
    started = time.monotonic()
    while True:
        status = db.execute(select(JobRecord.status).where(
            JobRecord.incident_id == incident_id, JobRecord.type == "verify_incident",
            JobRecord.status.in_(["queued", "running"]))).scalars().first()
        waited = time.monotonic() - started
        if status is None or waited >= (VERIFY_WAIT_SECONDS if status == "running" else VERIFY_QUEUED_GRACE_SECONDS):
            return
        db.rollback()  #Start a fresh snapshot for the next read
        time.sleep(1.0)


def investigate_incident(db: DbSession, incident_id: str, llm: Optional[LLMClient]) -> str:
    """Run the workflow. Returns the incident's final status."""
    incident = db.get(IncidentRecord, incident_id)
    if incident is None:
        raise ValueError("incident not found")
    if _already_done(db, incident_id):  #Never run the same agent version twice for an incident
        return incident.status
    _wait_for_verification(db, incident_id)
    db.execute(delete(AgentFindingRecord).where(AgentFindingRecord.incident_id == incident_id,
                                                AgentFindingRecord.agent_name != "visual_verification"))
    db.execute(delete(ReportRecord).where(ReportRecord.incident_id == incident_id))
    incident.status = "analyzing"
    db.commit()
    db.refresh(incident)
    verification = db.execute(select(VerificationRecord).where(VerificationRecord.incident_id == incident_id)
                              .order_by(VerificationRecord.created_at.desc())).scalars().first()
    #Only a candidate's verdict feeds the priority. A zone incident's check is display-only (policy unchanged).
    verdict = (verification.verdict if verification is not None and incident.rule_id in CANDIDATE_RULES
               else "unavailable")

    data = builders.load_incident_data(db, incident_id)
    complete = True

    #Step 1: Vision
    vision_finding = vision.run(builders.vision_context(data), None)
    _store(db, vision_finding)
    vision_ok = vision_finding.status == AgentStatus.COMPLETED
    complete &= vision_ok
    quality = vision_finding.output.get("evidence_quality", "unknown") if vision_ok else "unknown"
    gap_flagged = bool(vision_finding.output.get("gap_flagged")) if vision_ok else False

    #Step 2: Behavior
    behavior_finding = behavior.run(builders.behavior_context(data, quality, vision_finding.uncertainties), llm)
    _store(db, behavior_finding)
    behavior_ok = behavior_finding.status == AgentStatus.COMPLETED
    complete &= behavior_ok
    behavior_text = behavior_finding.interpretations[0].text if behavior_ok and behavior_finding.interpretations else None

    #Step 3: Risk (priority from code; a failure leaves the priority empty)
    risk_finding = risk.run(builders.risk_context(
        data, quality, behavior_text, not behavior_ok, not vision_ok,
        vision_finding.recommended_next_step.value if vision_finding.recommended_next_step else None, verdict), llm)
    _store(db, risk_finding)
    risk_ok = risk_finding.status == AgentStatus.COMPLETED
    complete &= risk_ok
    priority = risk_finding.output.get("review_priority") if risk_ok else None
    policy_id = risk_finding.output.get("policy_id") if risk_ok else None
    basis = risk_finding.interpretations[0].text if risk_ok and risk_finding.interpretations else None
    if risk_ok:
        incident.review_priority, incident.priority_provisional = priority, False
        db.commit()

    #Step 4: Investigator
    uncertainties = list(dict.fromkeys(
        vision_finding.uncertainties + behavior_finding.uncertainties + risk_finding.uncertainties))
    inv_finding, built = investigator.run(builders.investigator_context(
        data, uncertainties, gap_flagged, priority, policy_id, basis, behavior_text), llm)
    _store(db, inv_finding)
    inv_ok = inv_finding.status == AgentStatus.COMPLETED and bool(built)
    complete &= inv_ok
    if inv_ok:
        _store_report(db, data, built, [vision_finding, behavior_finding, risk_finding, inv_finding], priority, basis,
                      results_service.to_verification(verification) if verification is not None else None)

    final = "awaiting_human_review" if complete else "analysis_incomplete"
    db.execute(update(IncidentRecord).where(IncidentRecord.incident_id == incident_id).values(status=final))
    db.commit()
    finalize_run_if_done(db, incident.run_id)
    alerts_service.sync_alert(db, incident_id)  #Priority is final now: update the alert in place
    log_handler.info(f"Incident investigated incident_id={incident_id} status={final} priority={priority}")
    return final


def _store_report(db: DbSession, data: builders.IncidentData, built: dict, findings: list[AgentFinding],
                  priority: Optional[str], basis: Optional[str], verification=None) -> None:
    """Build the report, write evidence images and update the incident's summary fields."""
    incident = data.incident
    evidence = []
    refs = []
    for frame_number, caption in built["evidence"]:
        try:  #An evidence image that cannot be built is skipped; the frame stays referenced
            frames_service.get_annotated_frame(db, incident.run_id, frame_number, incident.track_id)
        except Exception as exc:  # pylint: disable=broad-exception-caught
            log_handler.warning(f"Evidence image skipped frame={frame_number} error={type(exc).__name__}")
        sample_ts = next((s.timestamp for s in data.samples if s.frame_number == frame_number), incident.start_seconds)
        evidence.append((incident.run_id, frame_number, sample_ts, caption))
        refs.append(FrameRef(run_id=incident.run_id, frame_number=frame_number))
    generation = built["generation"]
    provenance = generation.method if generation.method in (GenerationMethod.LLM,) else GenerationMethod.TEMPLATE_FALLBACK
    report = build_report(
        report_id=new_id("rpt"), incident_id=incident.incident_id, generated_at=datetime.now(timezone.utc),
        title=incident.title,
        session=ReportSession(name=data.session.name, camera_id=data.session.camera_id, location=data.session.location),
        priority=priority, priority_basis=basis, summary=built["summary"], summary_provenance=provenance,
        timeline=built["timeline"], rules=[RuleTriggered.model_validate(r) for r in incident.rules_triggered],
        evidence=evidence, uncertainties=built["uncertainties"],
        finding_refs=[ReportFindingRef(agent_name=f.agent_name, finding_id=f.finding_id) for f in findings],
        verification=verification,
    )
    db.add(ReportRecord(report_id=report.report_id, incident_id=incident.incident_id,
                        body=report.model_dump(mode="json")))
    incident.summary = built["summary"]
    incident.summary_provenance = provenance.value
    incident.uncertainties = built["uncertainties"]
    incident.evidence_frames = [r.model_dump(mode="json") for r in refs]
    db.commit()
