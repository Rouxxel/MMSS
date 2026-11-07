---
name: mmss-video-pipeline
description: "How to ingest and process video in the MMSS backend with OpenCV. Use when writing the VideoSource, frame sampler, metadata probe, timestamp mapping, frame JPEG storage, preview frames, progress and cancel handling in the analyze_run worker job, or when debugging wrong timestamps, variable frame rate, or color channel problems."
---

# Video pipeline in MMSS

Pipeline stages and storage layout: `documentation/technical/ARCHITECTURE.md` sections 5, 6, and 9. Requirements: PRD FR-VID and FR-DET.

## VideoSource

Everything downstream works on frames with timestamps. Keep that boundary.

```python
@dataclass(frozen=True)
class Frame:
    frame_number: int            # index in the source video
    timestamp_seconds: float     # video time, 3 decimals
    image: "np.ndarray"          # BGR uint8

class VideoSource(Protocol):
    fps: float
    width: int
    height: int
    frame_count: int
    def frames(self, sampling_fps: float) -> Iterator[Frame]: ...
```

Implementations: `FileVideoSource` (OpenCV) and `SyntheticVideoSource` (blank frames with correct timestamps, for tests). A future RTSP source would be a third. The pipeline never imports `cv2.VideoCapture` directly.

## Probing a file (upload time)

```python
cap = cv2.VideoCapture(str(path))
try:
    if not cap.isOpened(): raise MmssError("video-invalid", ...)
    fps = cap.get(cv2.CAP_PROP_FPS)
    count = int(cap.get(cv2.CAP_PROP_FRAME_COUNT))
    w, h = int(cap.get(cv2.CAP_PROP_FRAME_WIDTH)), int(cap.get(cv2.CAP_PROP_FRAME_HEIGHT))
    ok, first = cap.read()
    if not ok or fps <= 0 or count <= 0 or w <= 0 or h <= 0: raise MmssError("video-invalid", ...)
finally:
    cap.release()
```

- Always `release()` in `finally`.
- Duration is `count / fps`. Reject above `MAX_VIDEO_SECONDS` with `video-too-long`.
- Codec: read `CAP_PROP_FOURCC` and decode the four characters. Store it as metadata. Do not reject on codec name, because the decode check is what matters. Browser playback needs H.264, so the demo clip must be H.264.
- Some pip OpenCV builds cannot encode H.264. For tests that create fixtures, use the `mp4v` fourcc with `cv2.VideoWriter`. Keep one small committed H.264 clip (synthetic, no people) for streaming and codec tests.

## Timestamps

Single time axis: `video_timestamp_seconds`.

1. Read the first 100 frames sequentially. Collect `CAP_PROP_POS_MSEC / 1000` for each.
2. If the series is strictly increasing and each step is within 25% of `1 / fps`, set `timestamp_source = "container"`.
3. Otherwise use `"computed"`: `frame_number / fps`.
4. Store the choice on the `Video` record. The pipeline uses it for every frame.

Caveat: some backends report the time of the frame just decoded, others the time of the next frame. Write a test with a fixture video and confirm frame 0 maps to about 0.0 s. Round to 3 decimals when storing.

Variable frame rate breaks `computed` timestamps. Demo clips are transcoded ahead of time:

```text
ffmpeg -i raw.mov -vf fps=30 -c:v libx264 -pix_fmt yuv420p -movflags +faststart warehouse_demo.mp4
```

## Sampling

```python
step = max(1, round(source_fps / sampling_fps))
sample = (frame_number % step == 0)       # frame 0 is always sampled
```

- Clamp `sampling_fps` to `[0.5, source_fps]` before computing the step.
- Read sequentially. Seeking with `CAP_PROP_POS_FRAMES` is slow and can be inexact for some codecs.
- Skip unsampled frames cheaply: call `cap.grab()` for every frame and `cap.retrieve()` only for sampled ones.
- `frames_total` for progress is `ceil(frame_count / step)`.

```python
n = 0
while True:
    if not cap.grab():
        break
    if n % step == 0:
        ok, image = cap.retrieve()
        if ok:
            yield Frame(n, ts(n), image)
        else:
            # count a failed frame, continue
            ...
    n += 1
```

## The worker loop for one run

Per sampled frame, in this order:

1. Check `cancel_requested`. If set, stop cleanly.
2. Run the `general` detector on the raw frame in memory (boxes only).
3. Redact: blur faces and plates to get a `RedactedFrame`. On failure drop the frame and count it. See `mmss-redaction-privacy`.
4. Save the frame JPEG from the redacted frame (max width 1280, quality 80). In live mode do not save continuous frames.
5. Downscale the redacted frame for the other adapters. Keep the scale factor.
6. Run the other adapters on their schedules, merge, filter by confidence, scale boxes back to source pixels.
7. Track per group. Persist detections in one batch.
8. Update lifecycle and zone state machines, confirm candidates, associate, emit and persist events, evaluate incident rules, enqueue `verify_incident` for new incidents.
9. Every 10 frames, update progress and commit.

Live mode uses the same steps. Frames come from the live reader (latest frame at each tick), time is monotonic seconds since the run started plus `captured_at`, and the pre-roll buffer keeps redacted frames in memory. See `mmss-live-sources-alerts`.
Errors:

- Catch per-frame exceptions, log with `run_id` and `frame_number`, increment `frames_failed`, and continue.
- If `frames_failed / frames_processed` exceeds 5%, fail the run with a clear error.
- Never hold all frames in memory.

## Images

OpenCV frames are BGR. RF-DETR expects RGB. Convert once, at the detector boundary:

```python
rgb = cv2.cvtColor(bgr, cv2.COLOR_BGR2RGB)
```

JPEG encode and store:

```python
h, w = image.shape[:2]
if w > 1280:
    image = cv2.resize(image, (1280, round(h * 1280 / w)), interpolation=cv2.INTER_AREA)
ok, buf = cv2.imencode(".jpg", image, [cv2.IMWRITE_JPEG_QUALITY, 80])
secure_file_io.write_bytes(frame_path, buf.tobytes())
```

Stored frames may be smaller than the source. Detection boxes stay in source pixels. The annotated-frame code must scale boxes to the stored frame width.

Preview frame (`GET /preview-frame?t=`): open the capture, set `CAP_PROP_POS_MSEC = t * 1000`, read one frame, encode, return. This is the one place seeking is acceptable.

## Determinism (NFR-4)

- Process frames in order, single thread per run.
- Set `torch.set_num_threads(n)` to a fixed value from settings and call `torch.manual_seed(0)`.
- Compare two runs in a test (INV-11) ignoring IDs and wall-clock fields.

## Pitfalls

- Treating `CAP_PROP_FRAME_COUNT` as exact. Some containers report an estimate. Stop on the first failed `grab()`.
- Building paths from the uploaded filename. Use server IDs only.
- Forgetting that `cap.read()` returns `(False, None)` at the end, not an exception.
- Doing the inference resize on a copy, then drawing evidence boxes on the downscaled copy.
