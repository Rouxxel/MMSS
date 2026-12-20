"""
#############################################################################
### Contract examples
###
### @file contract_examples.py
### @author Sebastian Russo
### @date 2026
#############################################################################

One valid instance of every top-level contract model, built from the Phase 0 stubs.
Used by round-trip and forbid-extra tests.
"""

#Other files imports
from src.models.alert import AlertList
from src.models.detection import DetectionsResponse
from src.models.event import EventList
from src.models.incident import Incident
from src.models.report import IncidentReport
from src.models.run import AnalysisRun, RunStatusResponse
from src.models.session import Session
from src.models.source import Source
from src.models.system import Stats, SystemInfo
from src.models.verification import Verification
from src.models.zone import Zone
from tests.fixtures import contract_stubs as s

EXAMPLES = {
    "Zone": s.zone(),
    "Session": s.session(),
    "AnalysisRun": s.run(),
    "RunStatusResponse": s.run_status(),
    "DetectionsResponse": s.detections_response(),
    "Incident": s.incident(),
    "CandidateIncident": s.candidate_incident(),
    "Verification": s.verification(),
    "Alert": s.alert(),
    "Review": s.review(),
    "IncidentReport": s.report(),
    "Source": s.source(),
    "SystemInfo": s.system_info(),
    "Stats": s.stats(),
    "LiveStatus": s.live_status(),
    "Video": s.video(),
}

__all__ = ["EXAMPLES", "AlertList", "DetectionsResponse", "EventList", "Incident", "IncidentReport",
           "AnalysisRun", "RunStatusResponse", "Session", "Source", "Stats", "SystemInfo",
           "Verification", "Zone"]
