"""
#############################################################################
### Event engine (zone state machines, track lifecycle, emitter)
###
### @file engine.py
### @author Sebastian Russo
### @date 2026
#############################################################################

Pure logic, no I/O. Consumes per-frame observations of anonymous tracks and emits
structured events with run-scoped sequence numbers.

Rules (ARCHITECTURE section 5.2, resolved gaps G-1 and G-2):
- Entry/exit need N consecutive confirming frames; the event timestamp is the first
  frame of the confirmed run (a flicker shorter than N emits nothing).
- A frame where a track is unobserved neither confirms nor breaks a pending run.
- The dwell event fires once per stay at the first sampled frame whose dwell reaches
  the threshold. If that happens while an exit is pending (G-2) it is held: emitted
  if the track returns, or if the exit is confirmed at a time not before the held
  time; otherwise dropped.
- Events are numbered by a hold-back emitter (G-1): an event is released only when its
  timestamp is strictly below a watermark that no future event can undercut, so
  `sequence` order equals the sort key (timestamp, event type order, track, zone).
"""

#Native imports
from dataclasses import dataclass, field
from typing import Any, Callable, Optional, Sequence

#Third-party imports
from shapely.geometry import Polygon

from src.perception.confirmation import Confirmer

#Other files imports
from src.models.enums import EVENT_TYPE_ORDER, EventType
from src.utils.ids import new_id
from src.zones.geometry import is_inside

OUTSIDE, ENTERING, INSIDE, EXITING = "outside", "entering", "inside", "exiting"


@dataclass(frozen=True)
class ZoneSpec:
    """A zone as the engine needs it."""

    zone_id: str
    name: str
    polygon: Polygon
    groups: frozenset[str] = frozenset({"person"})
    dwell_threshold_seconds: Optional[float] = None
    alert_on_entry: bool = False


@dataclass(frozen=True)
class TrackObs:
    """One tracked object seen in one sampled frame. ``anchor`` is normalized (bottom-center)."""

    track_id: int
    object_group: str
    class_name: str
    confidence: float
    anchor: tuple[float, float]


@dataclass(frozen=True)
class CandidateObs:
    """A possible object of interest seen in one sampled frame (weapon-like, fire, smoke, hazard label, animal).

    ``key`` identifies the same object across frames: ``group:track_id`` for moving groups and a
    spatial key for static ones. ``attached_to`` and ``overlaps_track_id`` are position facts only.
    """

    key: str
    object_group: str
    class_name: str
    confidence: float
    track_id: Optional[int] = None
    detector: str = ""
    attached_to: Optional[dict[str, Any]] = None
    overlaps_track_id: Optional[int] = None


@dataclass(frozen=True)
class EngineConfig:
    """Pipeline constants (from the run config snapshot)."""

    entry_confirm_frames: int = 2
    exit_confirm_frames: int = 2
    track_lost_timeout_seconds: float = 2.0
    confirm_k: int = 3
    confirm_m: int = 5
    clear_after_seconds: float = 3.0


@dataclass
class EngineEvent:
    """An event produced by the engine. ``sequence`` is set when the event is released."""

    event_id: str
    event_type: EventType
    timestamp: float
    frame_number: int
    track_id: Optional[int]
    object_group: str
    class_name: str
    confidence: float
    zone_id: Optional[str] = None
    attributes: dict[str, Any] = field(default_factory=dict)
    sequence: int = 0
    subject_key: str = ""

    def sort_key(self) -> tuple[float, int, int, str]:
        """(timestamp, event type order, track id, zone id or candidate key)."""
        track = self.track_id if self.track_id is not None else -1
        return (round(self.timestamp, 3), EVENT_TYPE_ORDER[self.event_type], track,
                self.zone_id or self.subject_key)


@dataclass
class _Mark:
    """A moment of a track: used for run starts, entries and held dwell."""

    timestamp: float
    frame_number: int
    confidence: float


class _TrackInfo:
    def __init__(self, obs: TrackObs, ts: float, frame: int):
        self.track_id = obs.track_id
        self.object_group = obs.object_group
        self.class_name = obs.class_name
        self.first_ts = ts
        self.last_ts = ts
        self.last_frame = frame
        self.last_confidence = obs.confidence


class _ZoneMachine:
    """State machine of one (track, zone) pair."""

    def __init__(self, zone: ZoneSpec, track: _TrackInfo, owner: "EventEngine"):
        self.zone, self.track, self.owner = zone, track, owner
        self.state = OUTSIDE
        self.run_start: Optional[_Mark] = None
        self.count = 0
        self.entry: Optional[_Mark] = None
        self.entry_event_id: Optional[str] = None
        self.dwell_done = False
        self.held: Optional[_Mark] = None

    # --- helpers
    def _emit(self, event_type: EventType, mark: _Mark, attributes: Optional[dict] = None) -> str:
        return self.owner.add(self.track, event_type, mark, self.zone.zone_id, attributes or {})

    def pending_start(self) -> Optional[float]:
        """Start time of the pending run, or None when nothing is pending."""
        return self.run_start.timestamp if self.state in (ENTERING, EXITING) and self.run_start else None

    # --- transitions
    def step(self, ts: float, frame: int, confidence: float, inside: bool) -> None:
        cfg = self.owner.config
        mark = _Mark(ts, frame, confidence)
        if self.state == OUTSIDE:
            if inside:
                self.state, self.run_start, self.count = ENTERING, mark, 1
                self._maybe_confirm_entry(mark)
        elif self.state == ENTERING:
            if inside:
                self.count += 1
                self._maybe_confirm_entry(mark)
            else:
                self.state, self.run_start, self.count = OUTSIDE, None, 0
        elif self.state == INSIDE:
            if inside:
                self._check_dwell(mark)
            else:
                self.state, self.run_start, self.count = EXITING, mark, 1
                self._check_dwell(mark)  #May be held (G-2)
                if self.count >= cfg.exit_confirm_frames:
                    self._confirm_exit("left_zone")
        elif self.state == EXITING:
            if inside:
                self.state, self.run_start, self.count = INSIDE, None, 0
                if self.held is not None:  #Returned before the exit was confirmed: emit the held dwell
                    self._emit_dwell(self.held)
                    self.held = None
                self._check_dwell(mark)
            else:
                self.count += 1
                self._check_dwell(mark)
                if self.count >= cfg.exit_confirm_frames:
                    self._confirm_exit("left_zone")

    def _maybe_confirm_entry(self, mark: _Mark) -> None:
        if self.count < self.owner.config.entry_confirm_frames:
            return
        assert self.run_start is not None
        self.state = INSIDE
        self.entry = _Mark(self.run_start.timestamp, self.run_start.frame_number, self.run_start.confidence)
        self.run_start, self.count = None, 0
        self.dwell_done, self.held = False, None
        self.entry_event_id = self._emit(EventType.ZONE_ENTRY, self.entry)
        self._check_dwell(mark)

    def _check_dwell(self, mark: _Mark) -> None:
        threshold = self.zone.dwell_threshold_seconds
        if threshold is None or self.dwell_done or self.entry is None:
            return
        if round(mark.timestamp - self.entry.timestamp, 3) < threshold:
            return
        self.dwell_done = True
        if self.state == INSIDE:
            self._emit_dwell(mark)
        else:  #Exit pending: hold until the exit is confirmed or the track returns (G-2)
            self.held = mark

    def _emit_dwell(self, mark: _Mark) -> None:
        assert self.entry is not None
        self._emit(EventType.ZONE_DWELL_THRESHOLD_EXCEEDED, mark, {
            "threshold_seconds": self.zone.dwell_threshold_seconds,
            "dwell_seconds": round(mark.timestamp - self.entry.timestamp, 3),
            "entry_event_id": self.entry_event_id,
        })

    def _confirm_exit(self, reason: str) -> None:
        assert self.run_start is not None and self.entry is not None
        self._finish_stay(self.run_start, reason)

    def _finish_stay(self, exit_mark: _Mark, reason: str) -> None:
        assert self.entry is not None
        if self.held is not None and self.held.timestamp <= exit_mark.timestamp:
            self._emit_dwell(self.held)
        self._emit(EventType.ZONE_EXIT, exit_mark, {
            "reason": reason, "dwell_seconds": round(exit_mark.timestamp - self.entry.timestamp, 3),
            "entry_event_id": self.entry_event_id,
        })
        self.state, self.run_start, self.count = OUTSIDE, None, 0
        self.entry, self.entry_event_id, self.held = None, None, None

    def force_end(self, reason: str) -> None:
        """The track was lost or the video ended."""
        last = _Mark(self.track.last_ts, self.track.last_frame, self.track.last_confidence)
        if self.state == INSIDE:
            self._finish_stay(last, reason)
        elif self.state == EXITING:
            assert self.run_start is not None
            self._finish_stay(self.run_start, "left_zone")
        self.state, self.run_start, self.count = OUTSIDE, None, 0


class _CandidateInfo:
    """What the engine remembers about one candidate key."""

    def __init__(self, first: CandidateObs):
        self.latest = first
        self.first_ts = 0.0
        self.last_ts = 0.0
        self.frame_number = 0
        self.last_frame = 0
        self.last_confidence = first.confidence
        self.peak = first.confidence
        self._started = False

    def update(self, cand: CandidateObs, timestamp: float, frame_number: int) -> None:
        if not self._started:
            self.first_ts, self._started = timestamp, True
        self.latest, self.last_ts, self.frame_number, self.last_frame = cand, timestamp, frame_number, frame_number
        self.last_confidence = cand.confidence
        self.peak = max(self.peak, cand.confidence)


class EventEngine:
    """Feeds observations in, returns released events in sequence order."""

    def __init__(self, zones: list[ZoneSpec], config: Optional[EngineConfig] = None,
                 id_factory: Callable[[str], str] = new_id):
        self.zones = zones
        self.config = config or EngineConfig()
        self._new_id = id_factory
        self._tracks: dict[int, _TrackInfo] = {}
        self._machines: dict[tuple[int, str], _ZoneMachine] = {}
        self._buffer: list[EngineEvent] = []
        self._sequence = 0
        self._last_ts = 0.0
        self._confirmer = Confirmer(self.config.confirm_k, self.config.confirm_m, self.config.clear_after_seconds)
        self._candidates: dict[str, _CandidateInfo] = {}

    # --- used by the machines
    def add(self, track: _TrackInfo, event_type: EventType, mark: _Mark, zone_id: Optional[str],
            attributes: dict[str, Any]) -> str:
        event = EngineEvent(
            event_id=self._new_id("evt"), event_type=event_type, timestamp=round(mark.timestamp, 3),
            frame_number=mark.frame_number, track_id=track.track_id, object_group=track.object_group,
            class_name=track.class_name, confidence=mark.confidence, zone_id=zone_id, attributes=attributes,
        )
        self._buffer.append(event)
        return event.event_id

    # --- public API
    def process_frame(self, frame_number: int, timestamp: float, observations: list[TrackObs],
                      candidates: Sequence[CandidateObs] = (),
                      evaluated_groups: Optional[set[str]] = None) -> list[EngineEvent]:
        """Advance one sampled frame. Returns the events released by this frame, numbered."""
        self._last_ts = timestamp
        cand_seen = self._step_candidates(frame_number, timestamp, candidates, evaluated_groups)
        seen: set[int] = set()
        for obs in sorted(observations, key=lambda o: o.track_id):
            seen.add(obs.track_id)
            info = self._tracks.get(obs.track_id)
            if info is None:
                info = self._tracks[obs.track_id] = _TrackInfo(obs, timestamp, frame_number)
                self.add(info, EventType.TRACK_STARTED, _Mark(timestamp, frame_number, obs.confidence), None, {})
            info.last_ts, info.last_frame, info.last_confidence = timestamp, frame_number, obs.confidence
            for zone in self.zones:
                if info.object_group not in zone.groups:
                    continue
                machine = self._machines.setdefault((obs.track_id, zone.zone_id), _ZoneMachine(zone, info, self))
                machine.step(timestamp, frame_number, obs.confidence, is_inside(zone.polygon, obs.anchor))
        for track_id in sorted(set(self._tracks) - seen):
            info = self._tracks[track_id]
            if round(timestamp - info.last_ts, 3) >= self.config.track_lost_timeout_seconds:
                self._end_track(info, "track_lost")
        return self._release(self._watermark(timestamp, seen, cand_seen))

    def finish(self) -> list[EngineEvent]:
        """End of the video: close every live track and candidate and release everything."""
        for track_id in sorted(self._tracks):
            self._end_track(self._tracks[track_id], "video_end")
        for transition in self._confirmer.finish():
            self._emit_candidate_cleared(transition)
        return self._release(float("inf"))

    # --- candidates
    def _step_candidates(self, frame_number: int, timestamp: float, candidates: Sequence[CandidateObs],
                         evaluated_groups: Optional[set[str]] = None) -> set[str]:
        best: dict[str, CandidateObs] = {}
        for cand in candidates:  #One observation per key and frame: the most confident
            if cand.key not in best or cand.confidence > best[cand.key].confidence:
                best[cand.key] = cand
        for key, cand in best.items():
            info = self._candidates.get(key)
            if info is None:
                info = self._candidates[key] = _CandidateInfo(cand)
            info.update(cand, timestamp, frame_number)
        for transition in self._confirmer.update(timestamp, set(best), evaluated_groups):
            info = self._candidates[transition.key]
            if transition.kind == "detected":
                self._emit_candidate(EventType.CANDIDATE_DETECTED, info, timestamp, info.frame_number, {
                    "detector": info.latest.detector, "confirmations": transition.hits, "window": self.config.confirm_m,
                    "peak_confidence": round(info.peak, 4),
                    **({"attached_to": info.latest.attached_to} if info.latest.attached_to else {}),
                    **({"overlaps_track_id": info.latest.overlaps_track_id}
                       if info.latest.overlaps_track_id is not None else {}),
                })
            else:
                self._emit_candidate_cleared(transition)
        for key in [k for k in self._candidates if not self._confirmer.knows(k)]:
            del self._candidates[key]  #The confirmer dropped it: never confirmed and not seen for m frames
        return set(best)

    def _emit_candidate(self, event_type: EventType, info: "_CandidateInfo", timestamp: float, frame: int,
                        attributes: dict[str, Any]) -> None:
        latest = info.latest
        self._buffer.append(EngineEvent(
            event_id=self._new_id("evt"), event_type=event_type, timestamp=round(timestamp, 3), frame_number=frame,
            track_id=latest.track_id, object_group=latest.object_group, class_name=latest.class_name,
            confidence=info.last_confidence, zone_id=None, attributes={**attributes, "subject_key": latest.key},
            subject_key=latest.key,
        ))

    def _emit_candidate_cleared(self, transition) -> None:
        info = self._candidates.pop(transition.key, None)
        if info is None:
            return
        self._emit_candidate(EventType.CANDIDATE_CLEARED, info, transition.timestamp, info.last_frame, {
            "reason": transition.reason, "duration_seconds": round(transition.timestamp - info.first_ts, 3),
            "peak_confidence": round(info.peak, 4),
        })

    # --- internals
    def _end_track(self, info: _TrackInfo, reason: str) -> None:
        for (track_id, _), machine in sorted(self._machines.items(), key=lambda kv: kv[0]):
            if track_id == info.track_id:
                machine.force_end(reason)
        self.add(info, EventType.TRACK_ENDED, _Mark(info.last_ts, info.last_frame, info.last_confidence), None,
                 {"reason": reason})
        del self._tracks[info.track_id]
        for key in [k for k in self._machines if k[0] == info.track_id]:
            del self._machines[key]

    def _watermark(self, timestamp: float, seen: set[int], cand_seen: Optional[set[str]] = None) -> float:
        """No future event can have a timestamp below this value."""
        marks = [timestamp] + self._confirmer.pending_marks(cand_seen or set())
        for machine in self._machines.values():
            start = machine.pending_start()
            if start is not None:
                marks.append(start)
        for track_id, info in self._tracks.items():
            if track_id not in seen:  #Unseen but not yet declared lost: its end/exit would be at last_ts
                marks.append(info.last_ts)
        return min(marks)

    def _release(self, watermark: float) -> list[EngineEvent]:
        ready = sorted((e for e in self._buffer if e.timestamp < watermark), key=EngineEvent.sort_key)
        self._buffer = [e for e in self._buffer if e.timestamp >= watermark]
        for event in ready:
            self._sequence += 1
            event.sequence = self._sequence
        return ready
