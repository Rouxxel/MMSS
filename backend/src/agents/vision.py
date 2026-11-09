"""
#############################################################################
### Vision Analysis agent (deterministic)
###
### @file vision.py
### @author Sebastian Russo
### @date 2026
#############################################################################

Reports how trustworthy the visual data behind an incident is: coverage of the track in
the sampled frames, longest gap, low-confidence share, closeness to the zone boundary and
processing failures. No model is involved. It never raises: failures become a finding with
status `failed`.
"""

#Native imports
from datetime import datetime, timezone
from typing import Any, Optional

from src.agents import templates
from src.agents.candidates import is_candidate, vision_signals
from src.agents.contexts import VisionContext
from src.investigation.evidence import longest_gap
from src.investigation.views import format_time
from src.llm.client import LLMClient
from src.models.common import Generation
from src.models.enums import AgentName, AgentStatus, GenerationMethod, RecommendedNextStep
from src.models.finding import AgentFinding
from src.utils.ids import new_id

VERSION = "vision-v1"
COVERAGE_LIMIT = 0.85
GAP_LIMIT_SECONDS = 1.0
LOW_CONFIDENCE = 0.5
LOW_CONFIDENCE_SHARE = 0.20
BOUNDARY_DISTANCE = 0.02
BOUNDARY_SHARE = 0.30
POOR_COVERAGE = 0.6


def analyze(context: VisionContext) -> dict[str, Any]:
    """Signals, uncertainties and the evidence quality label."""
    samples = context.samples
    uncertainties: list[str] = []
    total = len(samples)
    observed = [s for s in samples if s.observed]
    coverage = len(observed) / total if total else 0.0
    gap_info: Optional[tuple[float, float]] = None
    gap = longest_gap(samples)
    if gap is not None:
        step = (samples[1].timestamp - samples[0].timestamp) if total > 1 else 0.0
        gap_len = round(gap[1].timestamp - gap[0].timestamp + step, 3)
        gap_info = (gap[0].timestamp, gap_len)
    low_share = (sum(1 for s in observed if (s.confidence or 0) < LOW_CONFIDENCE) / len(observed)) if observed else 0.0
    near = [s for s in observed if s.boundary_distance is not None and s.boundary_distance <= BOUNDARY_DISTANCE]
    boundary_share = len(near) / len(observed) if observed else 0.0

    if coverage < COVERAGE_LIMIT:
        uncertainties.append(templates.UNCERTAINTY_COVERAGE.format(percent=f"{coverage * 100:.0f}%"))
    gap_flagged = gap_info is not None and gap_info[1] >= GAP_LIMIT_SECONDS
    if gap_flagged and gap_info is not None:
        uncertainties.append(templates.UNCERTAINTY_GAP.format(
            length=f"{gap_info[1]:.1f}", start=format_time(gap_info[0])))
    if low_share > LOW_CONFIDENCE_SHARE:
        uncertainties.append(templates.UNCERTAINTY_LOW_CONFIDENCE.format(percent=f"{low_share * 100:.0f}%"))
    if boundary_share > BOUNDARY_SHARE:
        uncertainties.append(templates.UNCERTAINTY_BOUNDARY)
    if is_candidate(context.rules):
        uncertainties += vision_signals(context.rules[0], samples, context.rules[0].confirmations)
    if context.frames_failed > 0:
        uncertainties.append(templates.UNCERTAINTY_FRAMES_FAILED.format(count=context.frames_failed))

    if not uncertainties:
        quality = "good"
    elif len(uncertainties) == 1 and coverage >= POOR_COVERAGE:
        quality = "limited"
    else:
        quality = "poor"
    return {
        "coverage": round(coverage, 3), "longest_gap_seconds": round(gap_info[1], 3) if gap_info else 0.0,
        "low_confidence_share": round(low_share, 3), "boundary_proximity_share": round(boundary_share, 3),
        "evidence_quality": quality, "gap_flagged": gap_flagged, "uncertainties": uncertainties,
    }


def run(context: VisionContext, llm: Optional[LLMClient] = None) -> AgentFinding:  # pylint: disable=unused-argument
    """Run the agent. Never raises."""
    now = datetime.now(timezone.utc)
    base = dict(
        finding_id=new_id("fnd"), incident_id=context.incident_id, agent_name=AgentName.VISION_ANALYSIS,
        agent_version=VERSION, input_event_ids=[e.event_id for e in context.events], created_at=now,
        generation=Generation(method=GenerationMethod.DETERMINISTIC),
    )
    try:
        result = analyze(context)
    except Exception as exc:  # pylint: disable=broad-exception-caught
        return AgentFinding(status=AgentStatus.FAILED, error=f"{type(exc).__name__}", **base)
    output = {k: v for k, v in result.items() if k != "uncertainties"}
    return AgentFinding(
        status=AgentStatus.COMPLETED, uncertainties=result["uncertainties"], output=output,
        recommended_next_step=RecommendedNextStep.HUMAN_REVIEW_RECOMMENDED
        if result["evidence_quality"] == "poor" else None,
        **base,
    )
