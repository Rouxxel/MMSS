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
from typing import Any, Callable, Optional

#Third-party imports
from shapely.geometry import Polygon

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
class EngineConfig:
    """Pipeline constants (from the run config snapshot)."""

    entry_confirm_frames: int = 2
    exit_confirm_frames: int = 2
    track_lost_timeout_seconds: float = 2.0


@dataclass
class EngineEvent:
    """An event produced by the engine. ``sequence`` is set when the event is released."""

    event_id: str
    event_type: EventType
    timestamp: float
    frame_number: int
    track_id: int
    object_group: str
    class_name: str
    confidence: float
    zone_id: Optional[str] = None
    attributes: dict[str, Any] = field(default_factory=dict)
    sequence: int = 0

    def sort_key(self) -> tuple[float, int, int, str]:
        """(timestamp, event type order, track id, zone id)."""
        return (round(self.timestamp, 3), EVENT_TYPE_ORDER[self.event_type], self.track_id, self.zone_id or "")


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
    def process_frame(self, frame_number: int, timestamp: float, observations: list[TrackObs]) -> list[EngineEvent]:
        """Advance one sampled frame. Returns the events released by this frame, numbered."""
        self._last_ts = timestamp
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
        return self._release(self._watermark(timestamp, seen))

    def finish(self) -> list[EngineEvent]:
        """End of the video: close every live track and release everything."""
        for track_id in sorted(self._tracks):
            self._end_track(self._tracks[track_id], "video_end")
        return self._release(float("inf"))

    # --- internals
    def _end_track(self, info: _TrackInfo, reason: str) -> None:
        for (track_id, _zone_id), machine in sorted(self._machines.items(), key=lambda kv: kv[0]):
            if track_id == info.track_id:
                machine.force_end(reason)
        self.add(info, EventType.TRACK_ENDED, _Mark(info.last_ts, info.last_frame, info.last_confidence), None,
                 {"reason": reason})
        del self._tracks[info.track_id]
        for key in [k for k in self._machines if k[0] == info.track_id]:
            del self._machines[key]

    def _watermark(self, timestamp: float, seen: set[int]) -> float:
        """No future event can have a timestamp below this value."""
        marks = [timestamp]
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
