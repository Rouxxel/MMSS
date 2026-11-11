"""
#############################################################################
### Run comparison logic
###
### @file compare.py
### @author Sebastian Russo
### @date 2026
#############################################################################

Pure functions (no I/O, no model text): which settings differ between two run configuration snapshots,
and which incidents of one run correspond to which incidents of the other. Track numbers are not stable
across runs, so incidents match when they have the same rule, zone, object group and class and their
time intervals intersect. Matching is greedy by largest overlap, with ties broken by start time and
incident ID, so the result is deterministic.
"""

#Native imports
from dataclasses import dataclass
from typing import Any, Optional

SCALAR_FIELDS = (
    "sampling_fps", "confidence_threshold", "entry_confirm_frames", "exit_confirm_frames",
    "track_lost_timeout_seconds", "confirm_k", "confirm_m", "clear_after_seconds", "tracker",
    "pipeline_version", "llm_enabled", "policy_version",
)


@dataclass(frozen=True)
class IncidentKey:
    """What must be equal for two incidents to be the same finding in two runs."""

    rule_id: str
    zone_name: Optional[str]
    object_group: Optional[str]
    class_name: Optional[str]


@dataclass(frozen=True)
class IncidentRow:
    """An incident reduced to what matching needs."""

    incident_id: str
    key: IncidentKey
    start: float
    end: Optional[float]
    priority: Optional[str]


@dataclass(frozen=True)
class Pair:
    """A matched or unmatched incident. ``outcome`` is one of the four values of the API model."""

    outcome: str
    key: IncidentKey
    base: Optional[IncidentRow]
    other: Optional[IncidentRow]


def show(value: Any) -> str:
    """Stable text for a configuration value."""
    if value is None:
        return "off"
    if isinstance(value, bool):
        return "on" if value else "off"
    if isinstance(value, dict):
        return ", ".join(f"{k}={show(v)}" for k, v in sorted(value.items())) or "none"
    if isinstance(value, (list, tuple)):
        return ", ".join(show(v) for v in value) or "none"
    return str(value)


def _zones(config: dict) -> dict[str, dict]:
    return {z["name"]: z for z in config.get("zones") or []}


def _bank(config: dict) -> list[str]:
    return sorted(f"{e['name']}:{e['model']}" for e in config.get("detector_bank") or [])


def config_differences(base: dict, other: dict) -> list[tuple[str, str, str]]:
    """(field, base value, other value) for every setting that differs. Empty for equal configurations."""
    out: list[tuple[str, str, str]] = []
    for name in SCALAR_FIELDS:
        if base.get(name) != other.get(name):
            out.append((name, show(base.get(name)), show(other.get(name))))
    if (base.get("thresholds") or {}) != (other.get("thresholds") or {}):
        out.append(("thresholds", show(base.get("thresholds") or {}), show(other.get("thresholds") or {})))
    if _bank(base) != _bank(other):
        out.append(("detector_bank", show(_bank(base)), show(_bank(other))))
    for key in ("min_priority", "webhook_enabled"):
        a, b = (base.get("alerts") or {}).get(key), (other.get("alerts") or {}).get(key)
        if a != b:
            out.append((f"alerts.{key}", show(a), show(b)))
    base_zones, other_zones = _zones(base), _zones(other)
    for name in sorted(set(base_zones) | set(other_zones)):
        a, b = base_zones.get(name), other_zones.get(name)
        if a is None or b is None:
            out.append((f"zone '{name}'", "absent" if a is None else "present", "absent" if b is None else "present"))
            continue
        for rule in ("dwell_threshold_seconds", "alert_on_entry"):
            if a["rules"].get(rule) != b["rules"].get(rule):
                out.append((f"zone '{name}': {rule}", show(a["rules"].get(rule)), show(b["rules"].get(rule))))
        if a["rules"].get("groups") != b["rules"].get("groups"):
            out.append((f"zone '{name}': groups", show(a["rules"].get("groups")), show(b["rules"].get("groups"))))
        if a["polygon"] != b["polygon"]:
            out.append((f"zone '{name}': polygon", "drawn differently", "drawn differently"))
    return out


def _overlap(a: IncidentRow, b: IncidentRow) -> Optional[float]:
    """Length of the shared time (0 when the intervals only touch); None when they do not intersect."""
    a_end = a.end if a.end is not None else a.start
    b_end = b.end if b.end is not None else b.start
    shared = min(a_end, b_end) - max(a.start, b.start)
    return shared if shared >= 0 else None


def match_incidents(base: list[IncidentRow], other: list[IncidentRow]) -> list[Pair]:
    """Pair incidents of the two runs. Unmatched ones are reported as only in one run."""
    pairs: list[Pair] = []
    keys = sorted({r.key for r in base} | {r.key for r in other},
                  key=lambda k: (k.rule_id, k.zone_name or "", k.object_group or "", k.class_name or ""))
    for key in keys:
        left = sorted((r for r in base if r.key == key), key=lambda r: (r.start, r.incident_id))
        right = sorted((r for r in other if r.key == key), key=lambda r: (r.start, r.incident_id))
        candidates = []
        for a in left:
            for b in right:
                shared = _overlap(a, b)
                if shared is not None:
                    candidates.append((-shared, a.start, b.start, a.incident_id, b.incident_id, a, b))
        used_left: set[str] = set()
        used_right: set[str] = set()
        for _, _, _, _, _, a, b in sorted(candidates, key=lambda c: c[:5]):
            if a.incident_id in used_left or b.incident_id in used_right:
                continue
            used_left.add(a.incident_id)
            used_right.add(b.incident_id)
            pairs.append(Pair("same" if a.priority == b.priority else "priority_changed", key, a, b))
        pairs += [Pair("only_in_base", key, a, None) for a in left if a.incident_id not in used_left]
        pairs += [Pair("only_in_other", key, None, b) for b in right if b.incident_id not in used_right]
    return sorted(pairs, key=lambda p: (min(r.start for r in (p.base, p.other) if r is not None),
                                        p.key.rule_id, p.key.zone_name or "", p.outcome))
