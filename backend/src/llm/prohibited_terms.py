"""
#############################################################################
### Prohibited terms
###
### @file prohibited_terms.py
### @author Sebastian Russo
### @date 2026
#############################################################################

The single source of the prohibited-language list (SAFETY_AND_PRIVACY section 4.2, v0.2).
It has no imports on purpose, so tests, prompts and the grounding validator can all use it.
Fixed system sentences that negate a term (for example "does not indicate intent") are
constants and are not checked; only model output and generated templates are.
"""

PROHIBITED_TERMS = (
    "intruder", "suspect", "suspicious", "criminal", "crime", "thief", "theft", "burglar", "trespasser",
    "trespassing", "malicious", "intent", "intends", "intention", "threat", "threatening", "dangerous",
    "danger", "loiter", "loitering", "lurking", "illegal", "unauthorized", "guilty",
    "armed", "gunman", "shooter", "attacker", "assailant", "perpetrator", "terrorist",
)

#Words that describe a person's identity or appearance. Output containing them is rejected.
IDENTITY_TERMS = (
    "face", "faces", "facial", "gender", "male", "female", "man", "woman", "men", "women", "boy", "girl",
    "elderly", "teenager", "ethnic", "ethnicity", "race", "racial", "skin", "wearing", "dressed",
    "clothing", "clothes", "hoodie", "jacket", "uniform", "beard", "named",
)
