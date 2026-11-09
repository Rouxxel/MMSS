"""
#############################################################################
### k-of-m confirmation
###
### @file confirmation.py
### @author Sebastian Russo
### @date 2026
#############################################################################

Pure logic, no I/O. A candidate (a possible object of interest) exists only after it was
seen in at least `k` of the last `m` sampled frames. It is cleared after it has gone
unseen for `clear_after_seconds`, or when the run ends. This keeps a single noisy
detection from becoming an incident.

Timestamps: a detection is reported at the frame that reached `k` hits. A clearing is
reported at the last time the candidate was seen, like a lost track.
"""

#Native imports
from collections import deque
from dataclasses import dataclass, field
from typing import Optional


@dataclass(frozen=True)
class Transition:
    """A change of state of one candidate."""

    key: str
    kind: str  #"detected" or "cleared"
    timestamp: float
    reason: Optional[str] = None  #For "cleared": "absent" or "run_ended"
    hits: int = 0


@dataclass
class _State:
    window: deque
    last_seen: Optional[float] = None
    confirmed: bool = False
    first_seen: Optional[float] = None
    hits_total: int = 0


@dataclass
class Confirmer:
    """k-of-m confirmation for any number of candidate keys."""

    k: int = 3
    m: int = 5
    clear_after_seconds: float = 3.0
    _states: dict[str, _State] = field(default_factory=dict)

    def update(self, timestamp: float, seen_keys: set[str],
               evaluated_groups: Optional[set[str]] = None) -> list[Transition]:
        """
        Advance one sampled frame. ``seen_keys`` are the candidates detected in this frame.

        ``evaluated_groups`` lists the object groups whose detector actually ran in this frame (keys
        start with ``<group>:``). A group that did not run keeps its state, so a sign detector that
        runs every few seconds is counted only on the frames where it ran. ``None`` means all groups.
        """
        out: list[Transition] = []
        for key in sorted(seen_keys | set(self._states)):
            if evaluated_groups is not None and key not in seen_keys and key.split(":")[0] not in evaluated_groups:
                continue  #This group was not evaluated now, so there is no information about it
            state = self._states.setdefault(key, _State(window=deque(maxlen=self.m)))
            seen = key in seen_keys
            state.window.append(seen)
            if seen:
                state.last_seen = timestamp
                state.hits_total += 1
                state.first_seen = state.first_seen if state.first_seen is not None else timestamp
            hits = sum(state.window)
            if not state.confirmed and hits >= self.k:
                state.confirmed = True
                out.append(Transition(key, "detected", timestamp, hits=hits))
            elif state.confirmed and not seen and state.last_seen is not None \
                    and round(timestamp - state.last_seen, 3) >= self.clear_after_seconds:
                out.append(Transition(key, "cleared", state.last_seen, reason="absent", hits=state.hits_total))
                del self._states[key]
            elif not state.confirmed and hits == 0 and len(state.window) == self.m:
                del self._states[key]  #Nothing seen in the last m frames and never confirmed
        return out

    def pending_marks(self, seen_keys: set[str]) -> list[float]:
        """Last-seen times of confirmed candidates not seen now: their clearing cannot be earlier."""
        return [s.last_seen for key, s in self._states.items()
                if s.confirmed and key not in seen_keys and s.last_seen is not None]

    def finish(self) -> list[Transition]:
        """End of the run: clear every confirmed candidate at its last-seen time."""
        out = [Transition(key, "cleared", s.last_seen, reason="run_ended", hits=s.hits_total)
               for key, s in sorted(self._states.items()) if s.confirmed and s.last_seen is not None]
        self._states.clear()
        return out

    def knows(self, key: str) -> bool:
        """True while the key is tracked (pending or confirmed)."""
        return key in self._states

    def is_confirmed(self, key: str) -> bool:
        """True while the candidate is confirmed and not cleared."""
        state = self._states.get(key)
        return bool(state and state.confirmed)
