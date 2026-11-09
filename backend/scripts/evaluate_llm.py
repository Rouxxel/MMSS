"""
#############################################################################
### Manual evaluation of the text model
###
### @file evaluate_llm.py
### @author Sebastian Russo
### @date 2026
#############################################################################

Runs the Behavior, Risk and Investigator agents with the configured text model on ten
synthetic incidents (different stays, exit reasons and thresholds) and prints, for each
step, whether the model text was accepted or replaced by the template, with the text. Read
the output for tone and accuracy before the demo (PRD OQ-5, task B4.9).

Needs LLM_ENABLED=true, LLM_MODEL and (for hosted models) LLM_API_KEY in the environment
or backend/.env. Nothing is stored; no database is used.

Run from backend/:  python scripts/evaluate_llm.py
"""

#Native imports
import sys
from pathlib import Path

BACKEND_DIR = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(BACKEND_DIR))

#Other files imports
from src.agents import behavior, investigator, risk  # noqa: E402  pylint: disable=wrong-import-position
from src.agents.contexts import (  # noqa: E402  pylint: disable=wrong-import-position
    BehaviorContext, InvestigatorContext, RiskContext, build_allowed,
)
from src.investigation.views import EventView, FrameSample, RuleView, format_time  # noqa: E402  pylint: disable=wrong-import-position
from src.llm.client import build_llm_client  # noqa: E402  pylint: disable=wrong-import-position

CASES = [  # (dwell, threshold, exit reason, zone name)
    (43.0, 30.0, "left_zone", "Restricted equipment area"), (31.5, 30.0, "left_zone", "Loading bay"),
    (65.0, 30.0, "left_zone", "Restricted equipment area"), (120.0, 60.0, "left_zone", "Server room"),
    (40.0, 30.0, "track_lost", "Restricted equipment area"), (35.0, 30.0, "video_end", "Loading bay"),
    (12.0, 10.0, "left_zone", "Cold storage"), (200.0, 90.0, "left_zone", "Restricted equipment area"),
    (30.0, 30.0, "left_zone", "Dock 3"), (95.0, 45.0, "track_lost", "Workshop"),
]


def build(case_index: int, dwell: float, threshold: float, reason: str, zone: str):
    """Handcrafted contexts for one synthetic incident."""
    entry_ts = 19.0
    ids = [f"evt_{case_index:02d}{n:024d}" for n in (1, 2, 3)]

    def ev(n, kind, ts, **attrs):
        return EventView(event_id=ids[n], event_type=kind, timestamp=ts, display_time=format_time(ts),
                         frame_number=int(ts * 5), track_id=7, zone_id="zon_" + "0" * 26, zone_name=zone,
                         confidence=0.9, attributes=attrs)

    events = [ev(0, "zone_entry", entry_ts),
              ev(1, "zone_dwell_threshold_exceeded", entry_ts + threshold, threshold_seconds=threshold,
                 dwell_seconds=threshold, entry_event_id=ids[0]),
              ev(2, "zone_exit", entry_ts + dwell, reason=reason, dwell_seconds=dwell, entry_event_id=ids[0])]
    rules = [RuleView(rule_id="prolonged_presence", zone_name=zone, threshold_seconds=threshold, measured_seconds=dwell)]
    common = dict(incident_id="inc_" + "0" * 26, run_id="run_" + "0" * 26, track_id=7, session_name="Evaluation",
                  camera_id="SIM-CAM-01", rules=rules, events=events,
                  allowed=build_allowed(events, rules, frame_numbers=[e.frame_number for e in events]))
    return common, events


def main() -> None:
    """Print the evaluation."""
    llm = build_llm_client()
    if llm is None:
        raise SystemExit("Text model is not configured: set LLM_ENABLED=true and LLM_MODEL (and LLM_API_KEY).")
    accepted = total = 0
    for index, (dwell, threshold, reason, zone) in enumerate(CASES, start=1):
        common, events = build(index, dwell, threshold, reason, zone)
        print(f"\n=== Case {index}: {dwell} s in {zone}, threshold {threshold} s, exit {reason}")
        b = behavior.run(BehaviorContext(evidence_quality="good", **common), llm)
        r = risk.run(RiskContext(evidence_quality="good", behavior_summary=b.interpretations[0].text if b.interpretations else None, **common), llm)
        samples = [FrameSample(frame_number=i, timestamp=i * 0.2, observed=True, confidence=0.9) for i in range(5)]
        i, built = investigator.run(InvestigatorContext(
            title=f"Prolonged presence in configured zone: {zone}", track_events=[], samples=samples,
            available_frames=[e.frame_number for e in events], uncertainties=[], priority=r.output.get("review_priority"),
            policy_id=r.output.get("policy_id"), **common), llm)
        for name, finding, text in (("behavior", b, b.interpretations[0].text if b.interpretations else ""),
                                    ("risk", r, r.interpretations[0].text if r.interpretations else ""),
                                    ("investigator", i, built.get("summary", ""))):
            total += 1
            used_model = finding.generation.method.value == "llm"
            accepted += used_model
            print(f"[{name}] {finding.generation.method.value}"
                  f"{'' if used_model else ' (' + str(finding.generation.fallback_reason) + ')'}: {text}")
    print(f"\nModel text accepted in {accepted} of {total} steps. Review tone and accuracy by eye.")


if __name__ == "__main__":
    main()
