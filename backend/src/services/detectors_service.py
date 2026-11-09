"""
#############################################################################
### Detectors service
###
### @file detectors_service.py
### @author Sebastian Russo
### @date 2026
#############################################################################

Reports the detector bank (name, groups, model, schedule, availability) without
loading any model. Availability means the weights file exists.
"""

#Native imports
from pathlib import Path

#Other files imports
from src.core_specs.configuration.settings import get_settings
from src.models.enums import ObjectGroup
from src.models.run import DetectorBankEntry
from src.models.system import DetectorInfo
from src.perception.bank import load_bank_config


def list_detectors() -> list[DetectorInfo]:
    """All configured detectors with availability."""
    models_dir = Path(get_settings().models_dir)
    items = []
    for entry in load_bank_config():
        present = (models_dir / entry["weights"]).is_file()
        items.append(DetectorInfo(
            name=entry["name"], groups=[ObjectGroup(g) for g in entry["groups"]], model=entry["model"],
            available=present, reason=None if present else "weights not installed",
            every_n_frames=int(entry.get("every_n_frames", 1)),
        ))
    return items


def bank_entries(requested: list[str] | None) -> list[DetectorBankEntry]:
    """Entries for the run config snapshot. Raises KeyError(name) for unknown or unavailable detectors."""
    config = {e["name"]: e for e in load_bank_config()}
    info = {d.name: d for d in list_detectors()}
    names = requested if requested is not None else [n for n, d in info.items() if d.available]
    entries = []
    for name in names:
        if name not in info or not info[name].available:
            raise KeyError(name)
        entries.append(DetectorBankEntry(
            name=name, model=info[name].model, groups=info[name].groups, every_n_frames=info[name].every_n_frames,
            weights_sha256=config[name].get("weights_sha256"),
        ))
    return entries
