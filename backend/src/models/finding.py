"""
#############################################################################
### Agent finding contract
###
### @file finding.py
### @author Sebastian Russo
### @date 2026
#############################################################################

The output contract shared by all runtime agents (DATA_CONTRACTS.md section 3.9).
Observations restate pipeline facts and cite events. Interpretations are agent
reasoning and cite the events they are based on.
"""

#Native imports
from typing import Any, Optional

#Third-party imports
from pydantic import AwareDatetime, Field

#Other files imports
from src.models.base import MmssModel, SchemaVersion, ShortText
from src.models.common import FrameRef, Generation
from src.models.enums import AgentName, AgentStatus, InterpretationConfidence, RecommendedNextStep
from src.models.id_types import EventId, FindingId, IncidentId

"""FINDING MODELS-----------------------------------------------------------"""
class Observation(MmssModel):
    text: ShortText
    event_ids: list[EventId] = Field(min_length=1)


class Interpretation(MmssModel):
    text: ShortText
    basis_event_ids: list[EventId] = Field(min_length=1)
    confidence: InterpretationConfidence


class AgentFinding(MmssModel):
    schema_version: SchemaVersion = "1.0"
    finding_id: FindingId
    incident_id: IncidentId
    agent_name: AgentName
    agent_version: str
    status: AgentStatus
    input_event_ids: list[EventId] = Field(default_factory=list)
    observations: list[Observation] = Field(default_factory=list)
    interpretations: list[Interpretation] = Field(default_factory=list)
    uncertainties: list[ShortText] = Field(default_factory=list)
    evidence_frames: list[FrameRef] = Field(default_factory=list)
    recommended_next_step: Optional[RecommendedNextStep] = None
    #Agent specific structured data, defined in documentation/technical/RUNTIME_AGENTS.md
    output: dict[str, Any] = Field(default_factory=dict)
    generation: Generation
    error: Optional[str] = None
    created_at: AwareDatetime
