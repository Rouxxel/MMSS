---
name: mmss-redaction-privacy
description: "How to implement and review face and license plate redaction in MMSS. Use when writing or changing anything in backend/src/redaction, the RedactedFrame type, the frame store, evidence or crop writers, API image endpoints, the live view, the vision client, or when a task touches pixels that are stored, served, or sent. Covers YuNet face detection, plate fallback, pixelation, hold frames, fail-closed behavior, type enforcement, leak tests, and evaluation."
---

# Redaction and privacy

Design: `documentation/quality/PRIVACY_REDACTION.md`. Rules: `.kiro/steering/ai-safety.md` (rules 1, 7, 12, 13). Redaction reduces risk. It does not guarantee anonymity, and the README must say so.

## The one rule

Pixels leave memory only as a `RedactedFrame`. Pixels that are not redacted never reach disk, the API, the live view, a crop, an evidence image, or a model request.

The `general` detector may read the raw frame in memory because it outputs boxes only. Nothing else does.

## `RedactedFrame`

```python
# src/redaction/types.py
_TOKEN = object()          # module-private; only redactor.py imports it

@dataclass(frozen=True)
class RedactedFrame:
    image: "np.ndarray"            # BGR uint8, already blurred
    frame_number: int
    timestamp_seconds: float
    captured_at: datetime | None = None
    _token: object = field(default=None, repr=False)

    def __post_init__(self) -> None:
        if self._token is not _TOKEN:
            raise TypeError("RedactedFrame can only be created by Redactor.apply()")

def require_redacted(obj: object) -> "RedactedFrame":
    if not isinstance(obj, RedactedFrame):
        raise TypeError("a RedactedFrame is required here")
    return obj
```

- Call `require_redacted` at the top of every function that writes, serves, or sends an image: frame store, evidence writer, crop writer, API image responses, live frame cache, vision client.
- A unit test scans the source tree with `ast` and fails if `RedactedFrame(` is called anywhere outside `src/redaction/`.
- Keep image bytes out of logs, exceptions, and debug dumps. Do not print arrays.

## Redactor flow

```python
def apply(self, raw: Frame, vehicle_boxes: list[Box]) -> RedactionResult:
    img = raw.image.copy()                           # never blur in the caller's buffer
    faces = self._faces.detect(img)                  # list[Box] in source pixels
    plates = self._plates.detect(img, vehicle_boxes) # model boxes, or fallback bands
    boxes = self._hold.merge(faces + plates)         # keep last N frames' boxes
    for b in boxes:
        pixelate(img, expand(b, self.padding, img.shape))
    return RedactionResult(RedactedFrame(img, raw.frame_number, raw.timestamp_seconds, _token=_TOKEN),
                           faces=len(faces), plates=len(plates))
```

- Blur at full source resolution, before any downscale for inference and before JPEG encoding.
- Draw annotations (boxes, labels, zones) after redaction, on the redacted copy.
- Return counts only. Never store box coordinates for faces or plates.

## Faces: YuNet through OpenCV

```python
det = cv2.FaceDetectorYN.create(model_path, "", (w, h), score_threshold=0.5, nms_threshold=0.3, top_k=5000)
det.setInputSize((w, h))                 # must match the image you pass
_, faces = det.detect(image_bgr)         # None, or an array with one row per face
# row: x, y, w, h, then 5 landmark points (10 numbers), then the score. Use x, y, w, h only.
```

- Run on a downscaled copy (`REDACTION_INFERENCE_WIDTH`, default 640) and scale boxes up.
- Use a low score threshold. Blurring a false positive costs little. Missing a face costs a lot.
- Discard the landmarks immediately. Never keep them.
- Download the ONNX file at image build time with `scripts/download_weights.py` and verify its SHA-256. Check which OpenCV version the file requires.
- Missing or unloadable model: raise `redaction-unavailable` before the run starts.

## Plates

- If a plate model is installed (`PLATE_MODEL`), use its boxes.
- Otherwise blur the lower band of each vehicle box: from 55% of the box height to the bottom, across the full width. Set `plate_mode = fallback` on the run.
- Vehicle boxes come from the `general` detector via an injected `VehicleLocator`, so tests can pass scripted boxes.

## Pixelation

```python
def pixelate(img, box, cells=8, min_cell=8):
    x1, y1, x2, y2 = map(int, box)
    roi = img[y1:y2, x1:x2]
    h, w = roi.shape[:2]
    if h < 2 or w < 2:
        return
    cell = max(min_cell, min(h, w) // cells)
    small = cv2.resize(roi, (max(1, w // cell), max(1, h // cell)), interpolation=cv2.INTER_AREA)
    img[y1:y2, x1:x2] = cv2.resize(small, (w, h), interpolation=cv2.INTER_NEAREST)
```

- Pixelate, do not use a light Gaussian blur, which can be partly reversed.
- Expand boxes by `REDACTION_PADDING` (default 0.25) on each side and clip to the image.

## Hold frames

Keep the boxes from the last `REDACTION_HOLD_FRAMES` sampled frames (default 3) and apply them all. A detector miss on one frame then does not expose a face that was blurred a moment ago. Test with a scripted miss.

## Fail closed

| Situation | Behavior |
| --- | --- |
| Redaction raises | Drop the frame, increment `frames_failed` (reason `redaction`), continue |
| Above 5% of frames fail | Fail the run |
| Face model missing | `redaction-unavailable`, no run starts |
| Live: first frames fail | Source `degraded`, stop the live run |

There is no code path that stores or serves the raw frame as a fallback. There is no setting that turns redaction off. Tests use `FakeRedactor`, which takes scripted boxes and still applies the real pixelation.

## Where raw frames may exist

- A local variable for one iteration.
- The live reader's single latest-frame slot (memory only).
- Never in a queue that outlives the iteration, a cache, the pre-roll buffer, a temp file, or a thread that persists.

The pre-roll buffer stores `RedactedFrame` values only.

## Tests

| Test | Checks |
| --- | --- |
| Pixelation | Inside the scripted box changes, outside is identical, shape unchanged (P-15) |
| Irreversibility | Variance inside the region is below a small threshold |
| Padding and clipping | Boxes near edges stay inside the image |
| Hold frames | A box from frame N is applied on N+1 to N+3 |
| Fallback | No plate model: lower vehicle band is blurred |
| Fail closed | A raising fake redactor drops and counts the frame; more than 5% fails the run |
| Type enforcement | Frame store, evidence writer, API response, vision client raise `TypeError` for a raw array |
| Constructor scan | `RedactedFrame(` appears only in `src/redaction/` |
| Leak check | After a scripted run every JPEG on disk and every API image passes a "scripted face region is blurred" check |
| Real recall (`slow`) | Face and plate recall by size bucket on the labeled set |

## Evaluation

Build a small labeled set (consented or licensed images and clips) with faces at several sizes and angles and vehicles at several distances. Report recall per size bucket and the false blur rate. Put the table in the README and state failure cases (profile, masked, small, backlit, reflections). Target to aim for, then measure: 95% face recall for faces taller than 40 px in good light.

## Review checklist

- [ ] No function writes, serves, or sends an image without `require_redacted`.
- [ ] No `cv2.imwrite` or `imencode` on a raw frame.
- [ ] No raw frame in a queue, cache, or log.
- [ ] Faces and plates are counted, not stored.
- [ ] Failure paths drop the frame.
- [ ] Models are checked by hash.
- [ ] The README states the limits of blurring.

## Pitfalls

- Resizing before blurring, then upscaling the blur.
- Encoding to JPEG before blurring.
- Annotating the raw frame and then redacting.
- A helper that caches "the last frame" for convenience, raw.
- Using the same buffer for raw and redacted (the redactor copies first).
