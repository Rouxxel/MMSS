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
#The fixed disclaimer is appended by risk.py after this text, never written by a model or
#embedded in text a model might see, so these templates stop short of it.
RISK_DISCLAIMER = "Priority reflects configured site rules only and does not indicate intent."
RISK_PROLONGED = (
    "Review priority {priority} under {policy_id}: the track remained {measured} s against a {threshold} s "
    "threshold."
)
RISK_ENTRY = (
    "Review priority {priority} under {policy_id}: the track entered {zone}, which is configured to alert on "
    "entry."
)
SUMMARY = (
    "{title}. Anonymous track #{track_id} entered {zone} at {entry_time} and {exit_phrase} at {exit_time} "
    "({dwell} s). The configured {rule_label} condition was met. Review priority: {priority} ({policy_id}). "
    "{uncertainty_phrase} listed below."
)
SUMMARY_NO_PRIORITY = (
    "{title}. Anonymous track #{track_id} entered {zone} at {entry_time} and {exit_phrase} at {exit_time} "
    "({dwell} s). The configured {rule_label} condition was met. Review priority is unavailable. "
    "{uncertainty_phrase} listed below."
)
RULE_LABELS = {"prolonged_presence": "prolonged presence", "restricted_entry": "restricted entry"}

UNCERTAINTY_COVERAGE = "The track was observed in {percent} of sampled frames during the stay."
UNCERTAINTY_GAP = "The track was not detected for {length} s starting at {start}."
UNCERTAINTY_LOW_CONFIDENCE = "Detection confidence was below 0.5 in {percent} of frames."
UNCERTAINTY_BOUNDARY = (
    "The tracked position stayed close to the zone boundary; small position errors could change entry or exit times."
)
UNCERTAINTY_FRAMES_FAILED = "{count} sampled frames in this run could not be processed."
#Candidate incidents (an object of interest, not a person). Wording is about a detector label.
from src.investigation.views import OBJECT_PHRASES  # noqa: E402  pylint: disable=wrong-import-position,unused-import
CANDIDATE_RULE_LABELS = {
    "weapon_candidate": "weapon-like object candidate", "fire_or_smoke": "fire or smoke candidate",
    "hazard_label": "hazard label", "animal_presence": "animal presence",
}
BEHAVIOR_CANDIDATE = (
    "A possible {phrase}{subject} was detected from {start_time} to {end_time} ({duration} s) with peak confidence "
    "{confidence}{placement}. This is a detector label and has not been verified."
)
BEHAVIOR_CANDIDATE_ANIMAL = (
    "An animal ({class_name}){subject} was detected from {start_time} to {end_time} ({duration} s) with peak "
    "confidence {confidence}. This is a detector label and has not been verified."
)
RISK_CANDIDATE = (
    "Review priority {priority} under {policy_id}: a {phrase} candidate was detected with peak confidence "
    "{confidence}. Automated check: {verdict}."
)
SUMMARY_CANDIDATE = (
    "{title}. A possible {phrase} was detected from {start_time} to {end_time} ({duration} s){placement}. The configured "
    "{rule_label} condition was met. Review priority: {priority} ({policy_id}). "
    "{uncertainty_phrase} listed below."
)
UNCERTAINTY_CANDIDATE_RELIABILITY = (
    "Automated detection of this object class is unreliable at this distance. The video does not establish "
    "what the object is."
)
UNCERTAINTY_ANIMAL = "The automated class label may be wrong; the video does not establish what the animal is."
UNCERTAINTY_SMALL_BOX = "The detected box was smaller than 32 px tall in most frames."
UNCERTAINTY_LOW_PEAK = "Peak detection confidence was below 0.6."
UNCERTAINTY_FEW_CONFIRMATIONS = "The candidate was confirmed in only {count} sampled frames."
UNCERTAINTY_TRACK_LOST = "The track was lost at {time}; the actual exit time is unknown."
UNCERTAINTY_VIDEO_END = "The video ended at {time} while the track was still in the zone."


def uncertainty_phrase(count: int) -> str:
    """'1 uncertainty is' / '2 uncertainties are' (the summaries end with 'listed below.')."""
    return "1 uncertainty is" if count == 1 else f"{count} uncertainties are"
