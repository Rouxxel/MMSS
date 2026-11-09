"""
#############################################################################
### Agent text templates
###
### @file templates.py
### @author Sebastian Russo
### @date 2026
#############################################################################

Fixed neutral-language templates. They are the fallback for every model-written text and
the only source of incident titles and timeline descriptions. Fields are pre-formatted
values. These strings are checked against the prohibited-term list by a test.
"""

BEHAVIOR_PROLONGED = (
    "Anonymous track #{track_id} entered {zone} at {entry_time} and {exit_phrase} at {exit_time}, a stay of "
    "{dwell} s. This matches the configured prolonged presence rule (threshold {threshold} s)."
)
BEHAVIOR_ENTRY = (
    "Anonymous track #{track_id} entered {zone} at {entry_time} and {exit_phrase} at {exit_time}, a stay of "
    "{dwell} s. This matches the configured entry rule."
)
RISK_PROLONGED = (
    "Review priority {priority} under {policy_id}: the track remained {measured} s against a {threshold} s "
    "threshold. Priority reflects configured site rules only and does not indicate intent."
)
RISK_ENTRY = (
    "Review priority {priority} under {policy_id}: the track entered {zone}, which is configured to alert on "
    "entry. Priority reflects configured site rules only and does not indicate intent."
)
SUMMARY = (
    "{title}. Anonymous track #{track_id} entered {zone} at {entry_time} and {exit_phrase} at {exit_time} "
    "({dwell} s). The configured {rule_label} condition was met. Review priority: {priority} ({policy_id}). "
    "{uncertainty_count} uncertainties are listed below."
)
SUMMARY_NO_PRIORITY = (
    "{title}. Anonymous track #{track_id} entered {zone} at {entry_time} and {exit_phrase} at {exit_time} "
    "({dwell} s). The configured {rule_label} condition was met. Review priority is unavailable. "
    "{uncertainty_count} uncertainties are listed below."
)
RULE_LABELS = {"prolonged_presence": "prolonged presence", "restricted_entry": "restricted entry"}

UNCERTAINTY_COVERAGE = "The track was observed in {percent} of sampled frames during the stay."
UNCERTAINTY_GAP = "The track was not detected for {length} s starting at {start}."
UNCERTAINTY_LOW_CONFIDENCE = "Detection confidence was below 0.5 in {percent} of frames."
UNCERTAINTY_BOUNDARY = (
    "The tracked position stayed close to the zone boundary; small position errors could change entry or exit times."
)
UNCERTAINTY_FRAMES_FAILED = "{count} sampled frames in this run could not be processed."
UNCERTAINTY_TRACK_LOST = "The track was lost at {time}; the actual exit time is unknown."
UNCERTAINTY_VIDEO_END = "The video ended at {time} while the track was still in the zone."
