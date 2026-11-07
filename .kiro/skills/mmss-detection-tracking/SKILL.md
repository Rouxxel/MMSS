---
name: mmss-detection-tracking
description: "How to run person detection and anonymous tracking in MMSS with RF-DETR, Roboflow supervision, and the Roboflow trackers ByteTrack. Use when writing or changing the Detector or Tracker adapters, FakeDetector, PassthroughTracker, the benchmark script, model weights or licenses, CPU-only PyTorch installs, box scaling, or confidence thresholds."
---

# Detection and tracking in MMSS

Choices and licensing reasons: `documentation/technical/TECH_STACK.md` sections 3.6 and 6. Safety limits: `.kiro/steering/ai-safety.md` (no re-identification, no appearance features).

Always check the installed package versions before coding against these notes. APIs below were confirmed in the library docs, but constructor parameters change between releases.

## Protocols

```python
@dataclass(frozen=True)
class Box:
    x1: float; y1: float; x2: float; y2: float          # source pixels

@dataclass(frozen=True)
class Detection:
    box: Box
    confidence: float
    class_name: str                                    # "person" in the MVP
    track_id: int | None = None

class Detector(Protocol):
    name: str
    def detect(self, frame_bgr: "np.ndarray", frame_number: int) -> list[Detection]: ...

class Tracker(Protocol):
    def update(self, detections: list[Detection], frame_number: int) -> list[Detection]: ...
```

Implementations: `RFDetrDetector`, `FakeDetector`, `ByteTrackAdapter`, `PassthroughTracker`. The pipeline only sees the protocols.

## RF-DETR

- Package: `rfdetr`. Classes include `RFDETRNano`, `RFDETRSmall`, `RFDETRMedium`. Confirm the class names in the installed version.
- `model.predict(image, threshold=0.4)` returns a `supervision.Detections` for one image. Fields: `xyxy`, `confidence`, `class_id`.
- Input must be RGB. OpenCV gives BGR, so convert: `cv2.cvtColor(frame, cv2.COLOR_BGR2RGB)`.
- Load the model once per process (in the adapter constructor), not per frame.
- Keep only people. Do not hard-code the COCO class number. Look it up:

```python
from rfdetr.assets.coco_classes import COCO_CLASSES   # {class_id: name}
PERSON_IDS = {cid for cid, name in COCO_CLASSES.items() if name == "person"}
mask = np.isin(detections.class_id, list(PERSON_IDS))
detections = detections[mask]
```

- Downscale before inference to `INFERENCE_MAX_WIDTH` and scale boxes back:

```python
scale = min(1.0, max_width / frame.shape[1])
small = cv2.resize(frame, None, fx=scale, fy=scale, interpolation=cv2.INTER_AREA) if scale < 1 else frame
# ... detect on small ...
boxes = detections.xyxy / scale          # back to source pixels
```

- Clamp boxes to `[0, width]` and `[0, height]`, then drop boxes with zero area.
- Confidence threshold comes from the run config, range `[0.05, 0.95]`.

## Licensing (checked against RF-DETR docs)

- Base models Nano, Small, Medium, Large are Apache-2.0. Use these.
- XLarge and 2XLarge come from `rfdetr[plus]` under a different license (PML 1.0). Do not use them or install `rfdetr[plus]`.
- Record the exact checkpoint and its license in `backend/MODEL_LICENSES.md` during B8.
- `ultralytics` (AGPL-3.0) must not appear in `requirements.txt`. Check with `pip list | findstr ultralytics`.

## Tracking (ByteTrack from `trackers`)

```python
from trackers import ByteTrack

tracker = ByteTrack()                         # new instance per run
tracked = tracker.update(supervision_detections)
ids = tracked.tracker_id                      # numpy array aligned with detections
```

- Create a fresh tracker for every run so IDs restart and runs stay independent.
- Frame rate: the tracker's time units are frames. Because MMSS tracks the sampled sequence, pass `sampling_fps` as its frame rate, not the source fps. Check the constructor in the installed version (the project changelog mentions `frame_rate` and `lost_track_buffer` parameters, and invalid values raise `ValueError`).
- Tracks that are not confirmed yet can come back with an invalid ID (supervision uses `-1` for pending). Drop detections whose ID is `-1` or missing before events. They are not tracks yet.
- If the `trackers` API does not fit, `supervision`'s built-in ByteTrack is the fallback. Do not add trackers that use appearance features (DeepSORT and similar). That would be re-identification (PROH-3).
- Track loss for events is decided by our own lifecycle code (`track_lost_timeout_seconds`), not by the tracker's internal buffer. Set the tracker buffer so it is at least as long, and test with a scripted gap.

## Test doubles

`FakeDetector` reads a JSON script:

```json
{
  "frames": {
    "0":  [{ "track_id": 17, "box": [120, 80, 260, 420], "confidence": 0.94 }],
    "30": [{ "track_id": 17, "box": [130, 80, 270, 420], "confidence": 0.93 }]
  }
}
```

- Keys are source frame numbers. Missing keys mean no detections.
- `PassthroughTracker` copies `track_id` from the script. Use it for exact scenario tests.
- Also run some tests with the real `ByteTrack` on fake boxes to exercise tracking.

## Benchmark script (`scripts/benchmark_detector.py`)

- Variants: Nano and Small. Widths: 640 and 960. Run inside Docker on the demo laptop.
- Warm up with 3 frames, then time 30 frames. Report milliseconds per frame and frames per second.
- Print the result as a markdown table to paste into TECH_STACK.
- Decide the default model, `INFERENCE_MAX_WIDTH`, and `DEFAULT_SAMPLING_FPS` from the table. Check NFR-1 (2-minute 1080p clip at 5 fps in 4 minutes or less).

## CPU-only PyTorch and weights in the image

- Put `--extra-index-url https://download.pytorch.org/whl/cpu` at the top of `requirements.txt`.
- Pin the exact `torch` and `torchvision` versions.
- Add a smoke check in the image build or a test: `torch.cuda.is_available() is False` and `torch.version.cuda is None`.
- Download weights during `docker build` with a small script that instantiates the model once. Confirm the cache directory is inside the image layer and not in a runtime volume or the home directory of a different user.
- Run the container with the network blocked once to prove nothing downloads at runtime (NFR-10).

## Pitfalls

- Passing BGR into `predict`. Results look plausible but worse.
- Reusing one tracker across runs.
- Using the source frame rate for the tracker while feeding sampled frames.
- Forgetting to scale boxes back, which shifts every zone check.
- Counting `-1` IDs as real tracks.
