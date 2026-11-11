"""
#############################################################################
### Zones service
###
### @file zones_service.py
### @author Sebastian Russo
### @date 2026
#############################################################################

Read and replace the zones of a session. Polygons are validated by the pure
geometry module. The MVP accepts at most one zone per session.
"""

#Third-party imports
from sqlalchemy import delete, select
from sqlalchemy.orm import Session as DbSession

#Other files imports
from src.models.zone import Zone, ZoneInput, ZonesResponse
from src.resources.db.models import VideoRecord, ZoneRecord
from src.services.mappers import to_zone
from src.services.sessions_service import require_session
from src.utils.ids import new_id
from src.utils.problem_details import MmssError
from src.zones.geometry import ZoneInvalid, build_polygon

MAX_ZONES = 8  #Same limit as the request model; the event engine keeps one state machine per (track, zone)


def _load(db: DbSession, session_id: str) -> list[ZoneRecord]:
    return list(db.execute(
        select(ZoneRecord).where(ZoneRecord.session_id == session_id).order_by(ZoneRecord.position)
    ).scalars())


def get_zones(db: DbSession, session_id: str) -> ZonesResponse:
    """Zones of a session."""
    require_session(db, session_id)
    return ZonesResponse(zones=[to_zone(z) for z in _load(db, session_id)])


def put_zones(db: DbSession, session_id: str, zones: list[ZoneInput]) -> ZonesResponse:
    """Replace all zones. Zone IDs are kept for zones sent back with a known zone_id."""
    session = require_session(db, session_id)
    if len(zones) > MAX_ZONES:
        raise MmssError("zone-invalid", 422, f"A session supports at most {MAX_ZONES} zones.")
    names: dict[str, int] = {}
    for index, zone in enumerate(zones):  #Incident titles and reports name the zone, so names must tell zones apart
        key = " ".join(zone.name.split()).casefold()
        if key in names:
            raise MmssError(
                "zone-invalid", 422, "Zone names must be different from each other.",
                errors=[{"field": f"zones[{index}].name", "reason": f"same name as zones[{names[key]}]"}],
            )
        names[key] = index
    for index, zone in enumerate(zones):
        try:
            build_polygon(zone.polygon)
        except ZoneInvalid as exc:
            raise MmssError(
                "zone-invalid", 422, exc.detail,
                errors=[{"field": f"zones[{index}].polygon", "reason": exc.reason}],
            ) from exc

    existing_ids = {z.zone_id for z in _load(db, session_id)}
    db.execute(delete(ZoneRecord).where(ZoneRecord.session_id == session_id))
    for position, zone in enumerate(zones):
        keep = zone.zone_id if zone.zone_id in existing_ids else None
        db.add(ZoneRecord(
            zone_id=keep or new_id("zon"), session_id=session_id, name=zone.name,
            polygon=[list(p) for p in zone.polygon], rules=zone.rules.model_dump(mode="json"),
            position=position,
        ))
    has_video = db.execute(select(VideoRecord.video_id).where(VideoRecord.session_id == session_id)).first()
    if session.status in {"created", "video_uploaded", "ready"}:
        if has_video and zones:
            session.status = "ready"
        elif has_video:
            session.status = "video_uploaded"
        else:
            session.status = "created"
    db.commit()
    return ZonesResponse(zones=[to_zone(z) for z in _load(db, session_id)])


def zone_models(db: DbSession, session_id: str) -> list[Zone]:
    """Zones as models (used by later phases)."""
    return [to_zone(z) for z in _load(db, session_id)]
