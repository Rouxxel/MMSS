"""
#############################################################################
### Class registry
###
### @file registry.py
### @author Sebastian Russo
### @date 2026
#############################################################################

Maps every object group to the class names it may carry
(DETECTION_PIPELINE.md section 4). Training, runtime, and the contracts use this
one table. Faces and license plates are deliberately absent: they are handled by
the redaction stage and can never become detections.
"""

#Other files imports
from src.models.enums import ObjectGroup

"""REGISTRY-----------------------------------------------------------"""
CLASS_REGISTRY: dict[ObjectGroup, frozenset[str]] = {
    ObjectGroup.PERSON: frozenset({"person"}),
    ObjectGroup.ANIMAL: frozenset({
        "bird", "cat", "dog", "horse", "sheep", "cow", "elephant", "bear", "zebra", "giraffe",
        "other_animal",
    }),
    ObjectGroup.VEHICLE: frozenset({"car", "truck", "bus", "motorcycle", "bicycle"}),
    ObjectGroup.FIREARM_CANDIDATE: frozenset({"handgun", "long_gun"}),
    ObjectGroup.BLADED_CANDIDATE: frozenset({"knife", "other_blade"}),
    ObjectGroup.BLUNT_CANDIDATE: frozenset({"bat", "club", "hammer", "crowbar"}),
    ObjectGroup.FIRE: frozenset({"flame"}),
    ObjectGroup.SMOKE: frozenset({"smoke"}),
    ObjectGroup.HAZARD_LABEL: frozenset({
        "flammable", "oxidizer", "explosive", "toxic", "corrosive", "radioactive", "biohazard",
        "compressed_gas", "health_hazard", "environmental_hazard", "generic_warning",
    }),
    ObjectGroup.HAZARD_HOST: frozenset({
        "drum", "gas_cylinder", "cabinet", "container", "tank", "door", "vehicle",
    }),
}

#Groups whose objects move and are tracked with ByteTrack. The others are static.
MOVING_GROUPS = frozenset({
    ObjectGroup.PERSON, ObjectGroup.ANIMAL, ObjectGroup.VEHICLE,
    ObjectGroup.FIREARM_CANDIDATE, ObjectGroup.BLADED_CANDIDATE, ObjectGroup.BLUNT_CANDIDATE,
})
WEAPON_LIKE_GROUPS = frozenset({
    ObjectGroup.FIREARM_CANDIDATE, ObjectGroup.BLADED_CANDIDATE, ObjectGroup.BLUNT_CANDIDATE,
})

#Names that must never be registered as detection classes
FORBIDDEN_CLASS_NAMES = frozenset({"face", "faces", "license_plate", "plate", "number_plate"})


def is_valid_class(group: ObjectGroup, class_name: str) -> bool:
    """True when ``class_name`` is allowed for ``group``."""
    return class_name in CLASS_REGISTRY.get(group, frozenset())
