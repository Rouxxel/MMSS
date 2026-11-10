"""
#############################################################################
### Incident Investigator agent
###
### @file investigator.py
### @author Sebastian Russo
### @date 2026
#############################################################################

Builds the timeline, selects the evidence frames and writes the summary paragraph. Timeline,
evidence, uncertainties and title come from code. Only the summary may come from a model,
and only after validation; otherwise the template is used. The structured report is built
by the orchestrator from this agent's output.
"""

#Native imports
from datetime import datetime, timezone
from typing import Optional

#Third-party imports
from pydantic import BaseModel, ConfigDict, Field

from src.agents import templates
from src.agents.candidates import fixed_statement, is_candidate, phrase, placement_text
from src.agents.contexts import InvestigatorContext
from src.agents.narrative import narrate
from src.investigation.evidence import select_evidence
from src.investigation.report import merge_uncertainties
from src.investigation.timeline import build_timeline, exit_phrase
from src.llm.client import LLMClient
from src.models.common import Generation
from src.models.enums import AgentName, AgentStatus, GenerationMethod
from src.models.finding import AgentFinding
from src.utils.ids import new_id

VERSION = "investigator-v1"
PROMPT = "investigator-v1"


class SummaryReply(BaseModel):
    """Response model for the model call."""

    model_config = ConfigDict(extra="forbid")
    summary: str = Field(min_length=1, max_length=600)


def run(context: InvestigatorContext, llm: Optional[LLMClient] = None) -> tuple[AgentFinding, dict]:
    """Run the agent. Returns the finding and the data the report is built from. Never raises."""
    base = dict(
        finding_id=new_id("fnd"), incident_id=context.incident_id, agent_name=AgentName.INCIDENT_INVESTIGATOR,
        agent_version=VERSION, input_event_ids=[e.event_id for e in context.events],
        created_at=datetime.now(timezone.utc),
    )
    try:
        timeline = build_timeline(context.events, context.track_events)
        evidence = select_evidence(context.events, context.samples, set(context.available_frames), context.gap_flagged)
        rule = next((r for r in context.rules if r.rule_id == "prolonged_presence"), context.rules[0])
        candidate = is_candidate(context.rules)
        uncertainties = (merge_uncertainties(context.uncertainties, fixed=fixed_statement(rule)) if candidate
                         else merge_uncertainties(context.uncertainties))
        by_type = {e.event_type: e for e in context.events}
        if candidate:
            detected, cleared = by_type["candidate_detected"], by_type["candidate_cleared"]
            fields = dict(
                title=context.title, phrase=phrase(rule), start_time=detected.display_time, end_time=cleared.display_time,
                duration=f"{cleared.timestamp - detected.timestamp:.1f}", rule_label=templates.CANDIDATE_RULE_LABELS[rule.rule_id],
                priority=context.priority, policy_id=context.policy_id,
                uncertainty_phrase=templates.uncertainty_phrase(len(uncertainties)), placement=placement_text(context.events),
            )
            template_text = templates.SUMMARY_CANDIDATE.format(**fields)
            if not context.priority:
                template_text = template_text.replace(" Review priority: None (None).", " Review priority is unavailable.")
        else:
            entry, exit_event = by_type["zone_entry"], by_type["zone_exit"]
            fields = dict(
                title=context.title, track_id=context.track_id, zone=rule.zone_name or "the configured zone",
                entry_time=entry.display_time, exit_phrase=exit_phrase(exit_event), exit_time=exit_event.display_time,
                dwell=f"{float(exit_event.attributes.get('dwell_seconds', 0)):.1f}",
                rule_label=templates.RULE_LABELS.get(rule.rule_id, rule.rule_id), priority=context.priority,
                policy_id=context.policy_id, uncertainty_phrase=templates.uncertainty_phrase(len(uncertainties)),
            )
            template_text = (templates.SUMMARY if context.priority else templates.SUMMARY_NO_PRIORITY).format(**fields)
        reply, generation = narrate(
            llm, prompt=PROMPT, allowed=context.allowed_references(),
            payload={"title": context.title, "priority": context.priority, "policy_id": context.policy_id,
                     "rule": rule.model_dump(), "timeline": [{"time": e.display_time, "text": t} for e, t in timeline],
                     "behavior_summary": context.behavior_summary, "uncertainty_count": len(uncertainties),
                     "allowed_references": context.allowed},
            schema=SummaryReply, texts_of=lambda r: [r.summary], event_ids_of=lambda r: [],
            template=lambda: SummaryReply(summary=template_text),
        )
        finding = AgentFinding(
            status=AgentStatus.COMPLETED, uncertainties=uncertainties, generation=generation,
            output={"evidence_frame_count": len(evidence), "timeline_entries": len(timeline)}, **base,
        )
        return finding, {"timeline": timeline, "evidence": evidence, "uncertainties": uncertainties,
                         "summary": reply.summary, "generation": generation}
    except Exception as exc:  # pylint: disable=broad-exception-caught
        failed = AgentFinding(status=AgentStatus.FAILED, error=type(exc).__name__,
                              generation=Generation(method=GenerationMethod.DETERMINISTIC), **base)
        return failed, {}
