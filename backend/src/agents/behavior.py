"""
#############################################################################
### Behavior Analysis agent
###
### @file behavior.py
### @author Sebastian Russo
### @date 2026
#############################################################################

Verifies that the incident's events form the expected pattern for its rule, records how the
stay ended and by how much it exceeded the threshold, and writes a short neutral
explanation (template, or model text that passed validation). A pattern mismatch is a
pipeline bug and makes the finding `failed`.
"""

#Native imports
from datetime import datetime, timezone
from typing import Optional

#Third-party imports
from pydantic import BaseModel, ConfigDict, Field

from src.agents import templates
from src.agents.candidates import behavior_text, is_candidate
from src.agents.contexts import BehaviorContext
from src.agents.narrative import narrate
from src.investigation.timeline import exit_phrase
from src.llm.client import LLMClient
from src.models.common import Generation
from src.models.enums import AgentName, AgentStatus, GenerationMethod, InterpretationConfidence
from src.models.finding import AgentFinding, Interpretation, Observation
from src.utils.ids import new_id

VERSION = "behavior-v1"
PROMPT = "behavior-v1"
PATTERNS = {
    "restricted_entry": ["zone_entry", "zone_exit"],
    "prolonged_presence": ["zone_entry", "zone_dwell_threshold_exceeded", "zone_exit"],
}


class BehaviorReply(BaseModel):
    """Response model for the model call."""

    model_config = ConfigDict(extra="forbid")
    interpretation: str = Field(min_length=1, max_length=600)
    basis_event_ids: list[str] = Field(min_length=1, max_length=12)


def _pattern_ids(context: BehaviorContext, rule_id: str) -> Optional[list[str]]:
    """Event IDs in order when the events match the rule's pattern, else None."""
    zone_events = [e for e in context.events if e.event_type in ("zone_entry", "zone_dwell_threshold_exceeded", "zone_exit")]
    expected = PATTERNS[rule_id]
    return [e.event_id for e in zone_events] if [e.event_type for e in zone_events] == expected else None


def run(context: BehaviorContext, llm: Optional[LLMClient] = None) -> AgentFinding:
    """Run the agent. Never raises."""
    base = dict(
        finding_id=new_id("fnd"), incident_id=context.incident_id, agent_name=AgentName.BEHAVIOR_ANALYSIS,
        agent_version=VERSION, input_event_ids=[e.event_id for e in context.events],
        created_at=datetime.now(timezone.utc), uncertainties=list(context.vision_uncertainties[:0]),
    )
    try:
        if is_candidate(context.rules):
            return _run_candidate(context, llm, base)
        rule = next((r for r in context.rules if r.rule_id == "prolonged_presence"), context.rules[0])
        ordered = _pattern_ids(context, rule.rule_id)
        if ordered is None:
            return AgentFinding(status=AgentStatus.FAILED, error="pattern_mismatch",
                                generation=Generation(method=GenerationMethod.DETERMINISTIC), **base)
        by_id = {e.event_id: e for e in context.events}
        entry = next(by_id[i] for i in ordered if by_id[i].event_type == "zone_entry")
        exit_event = next(by_id[i] for i in ordered if by_id[i].event_type == "zone_exit")
        reason = exit_event.attributes.get("reason", "left_zone")
        dwell = float(exit_event.attributes.get("dwell_seconds", 0.0))
        excess = round(dwell - rule.threshold_seconds, 3) if rule.threshold_seconds is not None else None
        uncertainties = []
        if reason == "track_lost":
            uncertainties.append(templates.UNCERTAINTY_TRACK_LOST.format(time=exit_event.display_time))
        elif reason == "video_end":
            uncertainties.append(templates.UNCERTAINTY_VIDEO_END.format(time=exit_event.display_time))
        zone = rule.zone_name or "the configured zone"
        fields = dict(
            track_id=context.track_id, zone=zone, entry_time=entry.display_time,
            exit_phrase=exit_phrase(exit_event), exit_time=exit_event.display_time, dwell=f"{dwell:.1f}",
            threshold=f"{rule.threshold_seconds:.1f}" if rule.threshold_seconds is not None else "",
        )
        template_text = (templates.BEHAVIOR_PROLONGED if rule.rule_id == "prolonged_presence"
                         else templates.BEHAVIOR_ENTRY).format(**fields)
        reply, generation = narrate(
            llm, prompt=PROMPT, allowed=context.allowed_references(),
            payload={"incident": {"track_id": context.track_id, "rule": rule.model_dump(),
                                  "events": [e.model_dump() for e in context.events],
                                  "zone_name": zone, "session": context.session_name},
                     "allowed_references": context.allowed},
            schema=BehaviorReply, texts_of=lambda r: [r.interpretation], event_ids_of=lambda r: r.basis_event_ids,
            template=lambda: BehaviorReply(interpretation=template_text, basis_event_ids=ordered),
        )
        observations = [Observation(text=_observation(by_id[i]), event_ids=[i]) for i in ordered]
        return AgentFinding(
            status=AgentStatus.COMPLETED, observations=observations,
            interpretations=[Interpretation(text=reply.interpretation, basis_event_ids=reply.basis_event_ids,
                                            confidence=InterpretationConfidence.HIGH)],
            output={"pattern_matched": True, "rule_id": rule.rule_id, "ordered_event_ids": ordered,
                    "exit_reason": reason, "excess_seconds": excess},
            generation=generation, **{**base, "uncertainties": uncertainties},
        )
    except Exception as exc:  # pylint: disable=broad-exception-caught
        return AgentFinding(status=AgentStatus.FAILED, error=type(exc).__name__,
                            generation=Generation(method=GenerationMethod.DETERMINISTIC), **base)


def _observation(event) -> str:
    from src.investigation.timeline import describe  # pylint: disable=import-outside-toplevel
    return f"{event.display_time}: {describe(event)}"


def _run_candidate(context: BehaviorContext, llm: Optional[LLMClient], base: dict) -> AgentFinding:
    """Candidate incidents: the events must be candidate_detected then candidate_cleared."""
    rule = context.rules[0]
    types = [e.event_type for e in context.events if e.event_type in ("candidate_detected", "candidate_cleared")]
    if types != ["candidate_detected", "candidate_cleared"]:
        return AgentFinding(status=AgentStatus.FAILED, error="pattern_mismatch",
                            generation=Generation(method=GenerationMethod.DETERMINISTIC), **base)
    ordered = [e.event_id for e in context.events if e.event_type in ("candidate_detected", "candidate_cleared")]
    by_id = {e.event_id: e for e in context.events}
    cleared = by_id[ordered[1]]
    reason = cleared.attributes.get("reason", "absent")
    uncertainties = []
    if reason == "run_ended":
        uncertainties.append(templates.UNCERTAINTY_VIDEO_END.format(time=cleared.display_time).replace(
            "the track was still in the zone", "the candidate was still detected"))
    text = behavior_text(rule, context.events, context.track_id)
    reply, generation = narrate(
        llm, prompt=PROMPT, allowed=context.allowed_references(),
        payload={"incident": {"rule": rule.model_dump(), "events": [e.model_dump() for e in context.events],
                              "session": context.session_name}, "allowed_references": context.allowed},
        schema=BehaviorReply, texts_of=lambda r: [r.interpretation], event_ids_of=lambda r: r.basis_event_ids,
        template=lambda: BehaviorReply(interpretation=text, basis_event_ids=ordered),
    )
    return AgentFinding(
        status=AgentStatus.COMPLETED,
        observations=[Observation(text=_observation(by_id[i]), event_ids=[i]) for i in ordered],
        interpretations=[Interpretation(text=reply.interpretation, basis_event_ids=reply.basis_event_ids,
                                        confidence=InterpretationConfidence.MEDIUM)],
        output={"pattern_matched": True, "rule_id": rule.rule_id, "ordered_event_ids": ordered,
                "exit_reason": reason, "excess_seconds": None},
        generation=generation, **{**base, "uncertainties": uncertainties},
    )
