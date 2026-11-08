"""
#############################################################################
### Scenarios service
###
### @file scenarios_service.py
### @author Sebastian Russo
### @date 2026
#############################################################################

Loads scenario presets (zones and rules) from JSON files in SCENARIOS_DIR. Files
that fail validation are skipped and logged.
"""

#Native imports
import json

#Third-party imports
from pydantic import ValidationError

#Other files imports
from src.core_specs.configuration.settings import get_settings
from src.models.system import ScenarioList, ScenarioPreset
from src.utils.custom_logger import log_handler


def list_scenarios() -> ScenarioList:
    """All valid presets, sorted by scenario_id."""
    folder = get_settings().scenarios_dir
    items: list[ScenarioPreset] = []
    if folder.is_dir():
        for path in sorted(folder.glob("*.json")):
            try:
                items.append(ScenarioPreset.model_validate(json.loads(path.read_text(encoding="utf-8"))))
            except (OSError, ValueError, ValidationError) as exc:
                log_handler.warning(f"Scenario skipped file={path.name} error={type(exc).__name__}")
    return ScenarioList(items=sorted(items, key=lambda s: s.scenario_id))
