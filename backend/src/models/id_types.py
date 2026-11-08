"""
#############################################################################
### Prefixed ID types
###
### @file id_types.py
### @author Sebastian Russo
### @date 2026
#############################################################################

Annotated string types for each prefixed ULID (``ses_...``, ``run_...``). The
pattern is checked on every model that carries an ID. IDs are generated only in
``src/utils/ids.py``.
"""

#Native imports
from typing import Annotated

#Third-party imports
from pydantic import StringConstraints

#Other files imports
from src.utils.ids import PREFIXES, id_pattern


def _id_type(entity: str):
    return Annotated[str, StringConstraints(pattern=id_pattern(PREFIXES[entity]))]


SessionId = _id_type("session")
VideoId = _id_type("video")
ZoneId = _id_type("zone")
RunId = _id_type("run")
DetectionId = _id_type("detection")
EventId = _id_type("event")
IncidentId = _id_type("incident")
FindingId = _id_type("finding")
ReportId = _id_type("report")
ReviewId = _id_type("review")
JobId = _id_type("job")
SourceId = _id_type("source")
VerificationId = _id_type("verification")
AlertId = _id_type("alert")
