"""
#############################################################################
### Report builder and Markdown renderer
###
### @file report.py
### @author Sebastian Russo
### @date 2026
#############################################################################

Assembles the structured `IncidentReport` from values computed by code, and renders it as
Markdown with a provenance label on every block (Observed, AI interpretation, AI
interpretation (template), Human decision). Nothing here calls a model.
"""

#Native imports
from datetime import datetime
from typing import Optional

from src.investigation.views import EventView, format_time
from src.models.enums import GenerationMethod, ReviewPriority
from src.models.incident import RuleTriggered
from src.models.report import (
    EvidenceItem, IncidentReport, ReportFindingRef, ReportRule, ReportSession, ReportSummary, TimelineEntry,
)
from src.models.review import Review
from src.models.verification import Verification

PRIORITY_DISCLAIMER = "Priority reflects configured site rules. It does not indicate intent."
AUTHORIZATION_UNCERTAINTY = "The video does not establish whether the person was authorized to be in the area."
PRIORITY_UNAVAILABLE = "Review priority unavailable: the risk assessment step did not complete."

PROVENANCE_LABEL = {
    GenerationMethod.LLM: "AI interpretation",
    GenerationMethod.VLM: "AI interpretation",
    GenerationMethod.TEMPLATE_FALLBACK: "AI interpretation (template)",
    GenerationMethod.DETERMINISTIC: "Observed",
}


def merge_uncertainties(*groups: list[str], fixed: str = AUTHORIZATION_UNCERTAINTY) -> list[str]:
    """Union of all uncertainties in order, deduplicated, plus the fixed statement for the incident kind last."""
    seen: list[str] = []
    for group in groups:
        for text in group:
            if text not in seen and text != fixed:
                seen.append(text)
    seen.append(fixed)
    return seen


def build_report(
    *, report_id: str, incident_id: str, generated_at: datetime, title: str, session: ReportSession,
    priority: Optional[str], priority_basis: Optional[str], summary: str, summary_provenance: GenerationMethod,
    timeline: list[tuple[EventView, str]], rules: list[RuleTriggered],
    evidence: list[tuple[str, int, float, str]], finding_refs: list[ReportFindingRef], uncertainties: list[str],
    verification: Optional[Verification] = None,
) -> IncidentReport:
    """Build the report model. ``evidence`` items are (run_id, frame_number, timestamp, caption)."""
    return IncidentReport(
        report_id=report_id, incident_id=incident_id, generated_at=generated_at, title=title, session=session,
        review_priority=ReviewPriority(priority) if priority else None,
        priority_basis=priority_basis if priority else PRIORITY_UNAVAILABLE,
        summary=ReportSummary(text=summary, provenance=summary_provenance),
        timeline=[TimelineEntry(video_timestamp_seconds=e.timestamp, display_time=e.display_time,
                                event_id=e.event_id, description=text) for e, text in timeline],
        rules_triggered=[ReportRule(
            rule_id=r.rule_id, zone_name=r.zone_name, threshold_seconds=r.threshold_seconds,
            measured_seconds=r.measured_seconds, object_group=r.object_group, class_name=r.class_name,
        ) for r in rules],
        evidence=[EvidenceItem(run_id=run_id, frame_number=frame, video_timestamp_seconds=ts, caption=caption)
                  for run_id, frame, ts, caption in evidence],
        agent_findings=finding_refs, uncertainties=uncertainties, verification=verification,
    )


def _review_line(review: Review) -> str:
    parts = [f"{review.created_at.strftime('%Y-%m-%d %H:%M:%S UTC')} {review.reviewer_name}: {review.action.value}"]
    if review.dismiss_reason:
        parts.append(f"reason: {review.dismiss_reason.value}")
    if review.note:
        parts.append(f"note: {review.note}")
    return "; ".join(parts)


def render_markdown(report: IncidentReport) -> str:
    """Markdown with a provenance label on every section."""
    label = PROVENANCE_LABEL[report.summary.provenance]
    priority = report.review_priority.value.capitalize() if report.review_priority else "unavailable"
    lines = [
        f"# {report.title}", "",
        f"Session: {report.session.name} | Camera: {report.session.camera_id} | Location: {report.session.location}",
        "", f"**Review priority: {priority}**", "", PRIORITY_DISCLAIMER, "",
    ]
    if report.priority_basis:
        lines += [f"Basis ({label}): {report.priority_basis}", ""]
    lines += [f"## Summary ({label})", "", report.summary.text, "", "## Timeline (Observed)", ""]
    lines += [f"- {t.display_time}  {t.description}" for t in report.timeline]
    lines += ["", "## Rules triggered (Observed)", ""]
    for rule in report.rules_triggered:
        detail = f"{rule.rule_id.value}"
        if rule.zone_name:
            detail += f" in {rule.zone_name}"
        if rule.threshold_seconds is not None:
            detail += f", threshold {rule.threshold_seconds:.1f} s"
        if rule.measured_seconds is not None:
            detail += f", measured {rule.measured_seconds:.1f} s"
        lines.append(f"- {detail}")
    lines += ["", "## Evidence frames (Observed)", ""]
    lines += [f"- {e.caption}: frame {e.frame_number} at {format_time(e.video_timestamp_seconds)}"
              for e in report.evidence]
    if report.verification is not None:
        check = report.verification
        method = "AI interpretation" if check.method.value == "vlm" else "Observed"
        lines += ["", f"## Automated check ({method})", "", f"Verdict: {check.verdict.value.replace('_', ' ')}"]
        if check.object_description:
            lines.append(check.object_description)
        lines += [f"- {text}" for text in check.visible_evidence]
    lines += ["", "## Uncertainties", ""] + [f"- {u}" for u in report.uncertainties]
    lines += ["", "## Human review (Human decision)", ""]
    lines += [f"- {_review_line(r)}" for r in report.human_review] or ["- No review recorded yet."]
    lines += ["", "## Limitations", "", report.limitations, ""]
    return "\n".join(lines)
