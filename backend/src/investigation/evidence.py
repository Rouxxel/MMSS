"""
#############################################################################
### Evidence frame selection
###
### @file evidence.py
### @author Sebastian Russo
### @date 2026
#############################################################################

Chooses up to six evidence frames in a fixed order: entry, threshold, exit or last
observed, highest-confidence frame, and the edges of the longest detection gap when the
vision signals flagged one. Only frames that exist in the run are returned (INV-9).
"""

#Native imports
from typing import Optional

from src.investigation.views import EventView, FrameSample

MAX_EVIDENCE = 6


def longest_gap(samples: list[FrameSample]) -> Optional[tuple[FrameSample, FrameSample]]:
    """First and last sampled frame of the longest run of frames where the track was not observed."""
    best: Optional[tuple[FrameSample, FrameSample]] = None
    best_len = 0
    run: list[FrameSample] = []
    for sample in samples + [FrameSample(frame_number=-1, timestamp=0.0, observed=True)]:
        if not sample.observed:
            run.append(sample)
            continue
        if len(run) > best_len:
            best, best_len = (run[0], run[-1]), len(run)
        run = []
    return best


def select_evidence(
    incident_events: list[EventView], samples: list[FrameSample], available_frames: set[int], gap_flagged: bool,
) -> list[tuple[int, str]]:
    """List of (frame_number, caption)."""
    chosen: list[tuple[int, str]] = []

    def add(frame: Optional[int], caption: str) -> None:
        if frame is None or frame not in available_frames or any(f == frame for f, _ in chosen):
            return
        if len(chosen) < MAX_EVIDENCE:
            chosen.append((frame, caption))

    by_type = {e.event_type: e for e in incident_events}
    if "candidate_detected" in by_type:
        add(by_type["candidate_detected"].frame_number, "Candidate detected")
    if "candidate_cleared" in by_type:
        add(by_type["candidate_cleared"].frame_number, "Last observed")
    if "zone_entry" in by_type:
        add(by_type["zone_entry"].frame_number, "Zone entry")
    if "zone_dwell_threshold_exceeded" in by_type:
        add(by_type["zone_dwell_threshold_exceeded"].frame_number, "Threshold exceeded")
    if "zone_exit" in by_type:
        reason = by_type["zone_exit"].attributes.get("reason")
        add(by_type["zone_exit"].frame_number, "Zone exit" if reason == "left_zone" else "Last observed")
    observed = [s for s in samples if s.observed and s.confidence is not None]
    if observed:
        best = max(observed, key=lambda s: (s.confidence, -s.frame_number))
        add(best.frame_number, "Highest detection confidence")
    if gap_flagged:
        gap = longest_gap(samples)
        if gap is not None:
            add(gap[0].frame_number, "Start of a gap in detections")
            add(gap[1].frame_number, "End of a gap in detections")
    return chosen
