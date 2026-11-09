"""
#############################################################################
### Tracking
###
### @file tracking.py
### @author Sebastian Russo
### @date 2026
#############################################################################

`ByteTrackAdapter` runs one ByteTrack per moving object group (no appearance
features, so nothing can re-identify a person across videos). A new adapter is
created for every run, so IDs restart and runs stay independent. Raw tracker IDs
are mapped to run-wide sequential anonymous IDs (1, 2, 3, ...). Pending tracks
(ID -1) are dropped: they are not tracks yet.
"""

#Native imports
import math

#Third-party imports
import numpy as np
import supervision as sv
from trackers import ByteTrackTracker

from src.models.enums import ObjectGroup
from src.perception.types import Detection


class ByteTrackAdapter:
    """Per-group ByteTrack with run-wide anonymous IDs."""

    def __init__(self, sampling_fps: float, confidence_threshold: float, track_lost_timeout_seconds: float):
        self._fps = sampling_fps
        self._activation = confidence_threshold
        self._high = max(0.5, confidence_threshold)
        self._buffer = max(1, math.ceil(track_lost_timeout_seconds * 30))  #Counted in 30 FPS frames
        self._trackers: dict[ObjectGroup, ByteTrackTracker] = {}
        self._ids: dict[tuple[ObjectGroup, int], int] = {}
        self._next_id = 1

    def _tracker(self, group: ObjectGroup) -> ByteTrackTracker:
        if group not in self._trackers:
            self._trackers[group] = ByteTrackTracker(
                lost_track_buffer=self._buffer, frame_rate=self._fps,
                track_activation_threshold=self._activation, minimum_consecutive_frames=2,
                high_conf_det_threshold=self._high,
            )
        return self._trackers[group]

    def update(self, detections: list[Detection], frame_number: int) -> list[Detection]:
        """Track every group that has a tracker or detections this frame. Returns confirmed tracks only."""
        by_group: dict[ObjectGroup, list[Detection]] = {}
        for det in detections:
            by_group.setdefault(det.object_group, []).append(det)
        out: list[Detection] = []
        for group in sorted(set(by_group) | set(self._trackers), key=lambda g: g.value):
            dets = by_group.get(group, [])
            if dets:
                xyxy = np.array([[d.box.x1, d.box.y1, d.box.x2, d.box.y2] for d in dets], dtype=float)
                conf = np.array([d.confidence for d in dets], dtype=float)
                sv_dets = sv.Detections(xyxy=xyxy, confidence=conf, class_id=np.zeros(len(dets), dtype=int))
            else:
                sv_dets = sv.Detections.empty()
            tracked = self._tracker(group).update(sv_dets)
            if not dets or tracked.tracker_id is None:
                continue
            for det, raw_id in zip(dets, tracked.tracker_id):  #Output is aligned with the input order
                if raw_id is None or int(raw_id) < 0:
                    continue
                key = (group, int(raw_id))
                if key not in self._ids:
                    self._ids[key] = self._next_id
                    self._next_id += 1
                out.append(det.with_track(self._ids[key]))
        return out
