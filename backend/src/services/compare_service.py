"""
#############################################################################
### Run comparison service
###
### @file compare_service.py
### @author Sebastian Russo
### @date 2026
#############################################################################

Loads two runs of a session and builds the comparison from the stored configuration snapshots, event
counts and incidents. By default it compares the latest run (other) with the run before it (base).
Nothing is recomputed or re-run, and no model is involved.
"""

#Native imports
from typing import Optional

#Third-party imports
from sqlalchemy import func, select
from sqlalchemy.orm import Session as DbSession

#Other files imports
from src.investigation.compare import IncidentKey, IncidentRow, config_differences, match_incidents
from src.models.run import RunConfig
from src.models.run_compare import (
    ComparedRun, ComparisonSummary, ConfigDifference, EventTypeCount, IncidentBrief, IncidentComparison,
    RunComparison,
)
from src.resources.db.models import AnalysisRunRecord, EventRecord, IncidentRecord
from src.services.runs_service import to_run
from src.services.sessions_service import require_session
from src.utils.problem_details import MmssError


def _pick(db: DbSession, session_id: str, base_id: Optional[str], other_id: Optional[str]
          ) -> tuple[AnalysisRunRecord, AnalysisRunRecord]:
    runs = list(db.execute(select(AnalysisRunRecord).where(AnalysisRunRecord.session_id == session_id)
                           .order_by(AnalysisRunRecord.run_id.desc())).scalars())
    by_id = {r.run_id: r for r in runs}
    for given in (base_id, other_id):
        if given is not None and given not in by_id:
            raise MmssError("not-found", 404, "Run not found in this session.")
    if base_id and other_id:
        return by_id[base_id], by_id[other_id]
    if other_id:  #The run before the given one
        older = [r for r in runs if r.run_id < other_id]
        if not older:
            raise MmssError("not-found", 404, "There is no earlier run to compare with.")
        return older[0], by_id[other_id]
    if base_id:  #The latest run
        later = [r for r in runs if r.run_id != base_id]
        if not later or later[0].run_id < base_id:
            raise MmssError("not-found", 404, "There is no other run to compare with.")
        return by_id[base_id], later[0]
    if len(runs) < 2:
        raise MmssError("not-found", 404, "Two runs are needed to compare. Start another run first.")
    return runs[1], runs[0]


def _side(rec: AnalysisRunRecord) -> ComparedRun:
    run = to_run(rec)
    return ComparedRun(run_id=rec.run_id, status=run.status, sampling_fps=run.config.sampling_fps,
                       confidence_threshold=run.config.confidence_threshold, finished_at=rec.finished_at,
                       counts=run.counts)


def _incidents(db: DbSession, run_id: str) -> list[IncidentRecord]:
    return list(db.execute(select(IncidentRecord).where(IncidentRecord.run_id == run_id)
                           .order_by(IncidentRecord.start_seconds, IncidentRecord.incident_id)).scalars())


def _row(rec: IncidentRecord) -> IncidentRow:
    first = rec.rules_triggered[0] if rec.rules_triggered else {}
    return IncidentRow(rec.incident_id, IncidentKey(rec.rule_id, first.get("zone_name"), first.get("object_group"),
                                                    first.get("class_name")),
                       rec.start_seconds, rec.end_seconds, rec.review_priority)


def _brief(rec: IncidentRecord) -> IncidentBrief:
    return IncidentBrief(incident_id=rec.incident_id, title=rec.title, review_priority=rec.review_priority,
                         status=rec.status, track_id=rec.track_id, start_seconds=rec.start_seconds,
                         end_seconds=rec.end_seconds)


def _event_counts(db: DbSession, run_id: str) -> dict[str, int]:
    rows = db.execute(select(EventRecord.event_type, func.count()).where(EventRecord.run_id == run_id)
                      .group_by(EventRecord.event_type)).all()
    return {event_type: count for event_type, count in rows}


def compare_runs(db: DbSession, session_id: str, base_run_id: Optional[str], other_run_id: Optional[str]
                 ) -> RunComparison:
    """Build the comparison. 404 when the session has no two runs to compare."""
    require_session(db, session_id)
    base, other = _pick(db, session_id, base_run_id, other_run_id)
    base_incidents, other_incidents = _incidents(db, base.run_id), _incidents(db, other.run_id)
    records = {r.incident_id: r for r in base_incidents + other_incidents}
    pairs = match_incidents([_row(r) for r in base_incidents], [_row(r) for r in other_incidents])
    compared = [
        IncidentComparison(
            outcome=p.outcome, rule_id=p.key.rule_id, zone_name=p.key.zone_name,
            base=_brief(records[p.base.incident_id]) if p.base else None,
            other=_brief(records[p.other.incident_id]) if p.other else None,
        ) for p in pairs
    ]
    base_events, other_events = _event_counts(db, base.run_id), _event_counts(db, other.run_id)
    summary = ComparisonSummary(
        same=sum(p.outcome == "same" for p in pairs), priority_changed=sum(p.outcome == "priority_changed" for p in pairs),
        only_in_base=sum(p.outcome == "only_in_base" for p in pairs),
        only_in_other=sum(p.outcome == "only_in_other" for p in pairs))
    return RunComparison(
        session_id=session_id, base=_side(base), other=_side(other),
        config_differences=[ConfigDifference(field=f, base=a, other=b) for f, a, b in config_differences(
            RunConfig.model_validate(base.config).model_dump(mode="json"),
            RunConfig.model_validate(other.config).model_dump(mode="json"))],
        event_counts=[EventTypeCount(event_type=t, base=base_events.get(t, 0), other=other_events.get(t, 0))
                      for t in sorted(set(base_events) | set(other_events))],
        incidents=compared, summary=summary,
    )
