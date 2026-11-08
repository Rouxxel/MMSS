"""
#############################################################################
### Zone contracts
###
### @file zone.py
### @author Sebastian Russo
### @date 2026
#############################################################################

A restricted zone is a normalized polygon plus its rules. Shape and range are
checked here. Simplicity (no self-intersection) and area are checked by the
geometry module with Shapely, which models never import.
"""

#Native imports
from typing import Annotated, Optional

#Third-party imports
from pydantic import Field

#Other files imports
from src.models.base import MmssModel, SchemaVersion
from src.models.enums import ObjectGroup
from src.models.id_types import SessionId, ZoneId

"""ZONE MODELS-----------------------------------------------------------"""
Coordinate = Annotated[float, Field(ge=0.0, le=1.0)]
Point = tuple[Coordinate, Coordinate]


class ZoneRules(MmssModel):
    alert_on_entry: bool = False
    dwell_threshold_seconds: Optional[float] = Field(default=None, ge=1, le=3600)
    #Object groups this zone applies to. Default: people only.
    groups: list[ObjectGroup] = Field(default_factory=lambda: [ObjectGroup.PERSON], min_length=1)


class ZoneInput(MmssModel):
    """A zone as sent by the client. ``zone_id`` is set only to keep an existing zone."""

    zone_id: Optional[ZoneId] = None
    name: str = Field(min_length=1, max_length=80)
    polygon: list[Point] = Field(min_length=3, max_length=32)
    rules: ZoneRules = Field(default_factory=ZoneRules)


class Zone(MmssModel):
    schema_version: SchemaVersion = "1.0"
    zone_id: ZoneId
    session_id: SessionId
    name: str = Field(min_length=1, max_length=80)
    polygon: list[Point] = Field(min_length=3, max_length=32)
    rules: ZoneRules


class ZonesPut(MmssModel):
    """Body of ``PUT /zones``. Replaces all zones (MVP: exactly one, enforced by the service)."""

    zones: list[ZoneInput] = Field(max_length=8)


class ZonesResponse(MmssModel):
    zones: list[Zone]
