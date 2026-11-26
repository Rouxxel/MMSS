"""
#############################################################################
### Safety and Risk Assessment agent
###
### @file risk.py
### @author Sebastian Russo
### @date 2026
#############################################################################

Computes the review priority with `priority_for` (policy-v2) and explains it. The priority
and policy ID always come from code; the model can only reword the explanation, and its
reply is validated. Evidence quality never raises or lowers the priority: weak evidence is
listed as insufficient evidence instead.
"""

#Native imports
from datetime import datetime, timezone
from typing import Optional

#Third-party imports
from pydantic import BaseModel, ConfigDict, Field

from src.agents import templates
from src.agents.candidates import is_candidate, phrase
from src.agents.contexts import RiskContext
from src.agents.narrative import narrate
from src.incidents.policy import priority_for
from src.llm.client import LLMClient
from src.models.common import Generation
from src.models.enums import AgentName, AgentStatus, GenerationMethod, InterpretationConfidence, RecommendedNextStep
from src.models.finding import AgentFinding, Interpretation
from src.utils.ids import new_id

VERSION = "risk-v1"
PROMPT = "risk-v1"
POLICY_VERSION = "policy-v2"


class RiskReply(BaseModel):
    """Response model for the model call."""

    model_config = ConfigDict(extra="forbid")
    basis: str = Field(min_length=1, max_length=600)


def run(context: RiskContext, llm: Optional[LLMClient] = None) -> AgentFinding:
    """Run the agent. Never raises."""
    base = dict(
        finding_id=new_id("fnd"), incident_id=context.incident_id, agent_name=AgentName.SAFETY_RISK_ASSESSMENT,
        agent_version=VERSION, input_event_ids=[e.event_id for e in context.events],
        created_at=datetime.now(timezone.utc),
    )
    try:
        rule = next((r for r in context.rules if r.rule_id == "prolonged_presence"), context.rules[0])
        priority, policy_id = priority_for(
            rule.rule_id, measured=rule.measured_seconds, threshold=rule.threshold_seconds,
            detector_confidence=rule.peak_confidence or 0.0, label_class=rule.class_name,
            verdict=context.verdict if is_candidate(context.rules) else "unavailable",  #Zone rules ignore verdicts
        )
        insufficient = []
        if context.evidence_quality in ("limited", "poor"):
            insufficient.append(f"Evidence quality is {context.evidence_quality}.")
        if context.behavior_failed:
            insufficient.append("The behavior analysis step did not complete.")
        if context.vision_failed:
            insufficient.append("The vision analysis step did not complete.")
        zone = rule.zone_name or "the configured zone"
        template = (templates.RISK_PROLONGED if rule.rule_id == "prolonged_presence" else templates.RISK_ENTRY)
        if is_candidate(context.rules):
            template = templates.RISK_CANDIDATE
        template_text = template.format(
            priority=priority, policy_id=policy_id, zone=zone,
            phrase=phrase(rule), verdict=context.verdict.replace("_", " "), confidence=f"{rule.peak_confidence or 0:.2f}",
            measured=f"{rule.measured_seconds:.1f}" if rule.measured_seconds is not None else "",
            threshold=f"{rule.threshold_seconds:.1f}" if rule.threshold_seconds is not None else "",
        )
        reply, generation = narrate(
            llm, prompt=PROMPT, allowed=context.allowed_references(),
            payload={"priority": priority, "policy_id": policy_id, "rule": rule.model_dump(),
                     "behavior_summary": context.behavior_summary, "allowed_references": context.allowed},
            schema=RiskReply, texts_of=lambda r: [r.basis], event_ids_of=lambda r: [],
            template=lambda: RiskReply(basis=template_text),
        )
        #The disclaimer is appended by code, never written by the model or embedded in text a model might see.
        basis_text = f"{reply.basis} {templates.RISK_DISCLAIMER}"
        step = (RecommendedNextStep.HUMAN_REVIEW_OPTIONAL if priority == "low"
                else RecommendedNextStep.HUMAN_REVIEW_RECOMMENDED)
        if context.recommended_by_vision == RecommendedNextStep.HUMAN_REVIEW_RECOMMENDED.value:
            step = RecommendedNextStep.HUMAN_REVIEW_RECOMMENDED
        return AgentFinding(
            status=AgentStatus.COMPLETED,
            interpretations=[Interpretation(text=basis_text, basis_event_ids=[e.event_id for e in context.events][:12],
                                            confidence=InterpretationConfidence.HIGH)],
            uncertainties=insufficient, recommended_next_step=step,
            output={"review_priority": priority, "policy_id": policy_id, "policy_version": POLICY_VERSION,
                    "insufficient_evidence": insufficient},
            generation=generation, **base,
        )
    except Exception as exc:  # pylint: disable=broad-exception-caught
        return AgentFinding(status=AgentStatus.FAILED, error=type(exc).__name__,
                            generation=Generation(method=GenerationMethod.DETERMINISTIC), **base)
