# MMSS Privacy Redaction (Faces and License Plates)

| Field | Value |
| --- | --- |
| Document version | 0.2 (draft) |
| Last updated | 2026-11-07 |
| Related | [SAFETY_AND_PRIVACY.md](SAFETY_AND_PRIVACY.md), [DETECTION_PIPELINE.md](../technical/DETECTION_PIPELINE.md), [LIVE_SOURCES.md](../technical/LIVE_SOURCES.md) |

Redaction is the first stage of the pipeline. It exists so that faces and license plates are blurred before anything is stored, displayed, or sent to another service. It reduces privacy risk. It does not remove it, and it is not a guarantee.

---

## 1. Rules

1. Detect faces and license plates on every sampled frame, then blur them in the raw frame in memory.
2. Everything downstream receives only the blurred result, typed `RedactedFrame`.
3. Redaction is fail-closed. If it did not complete for a frame, that frame is dropped: not stored, not served, not analyzed, not sent.
4. Face detection here exists only to find where to blur. No recognition, no embeddings, no landmarks kept, no crops kept, no attributes.
5. Faces and plates are never saved as detections or events. Only counts per run are kept.
6. There is no setting that turns redaction off. Tests use a fake redactor.

## 2. Where it sits

```mermaid
flowchart LR
    SRC[Frame source] --> RAW[Raw frame<br/>memory only]
    RAW --> FD[Face detector]
    RAW --> PD[Plate detector]
    FD --> BL[Pixelate regions]
    PD --> BL
    BL --> RF[RedactedFrame]
    RF --> DET[Detector bank]
    RF --> STORE[Frame store, evidence, crops]
    RF --> API[API frame endpoints]
    RF --> VLM[Verification client]
    RAW -. never .-> STORE
    RAW -. never .-> API
    RAW -. never .-> VLM
```

The `RedactedFrame` type can only be created by `Redactor.apply()`. Functions that write an image, serve an image, or send an image accept `RedactedFrame` and nothing else. A test and a code review rule enforce this (INV-13, INV-14).

## 3. Models

| Target | Model | License | Notes |
| --- | --- | --- | --- |
| Faces | YuNet (`face_detection_yunet`), run with OpenCV `FaceDetectorYN` | MIT (weights from the OpenCV model zoo) | Small and fast on CPU. Download the ONNX file at image build time and record its hash. |
| License plates | Plate detector fine-tuned by the team (RF-DETR) on a licensed plate dataset | Depends on dataset. Audit first. | No permissive ready-made model was confirmed. Training is a Phase 5 task. |
| Plate fallback | Blur the lower band of every detected vehicle box | n/a | Used when the plate model is missing or unsure. Coarse and safe. |

YuNet outputs boxes and five landmark points. Only the box is used. The landmarks are discarded immediately.

Vehicle boxes for the fallback come from the `general` detector. The `general` adapter runs once per sampled frame on the raw frame in memory. Its boxes feed both the redactor and the rest of the pipeline, so the model does not run twice. Boxes are numbers, not pixels. Every other adapter, and everything that stores, serves, or sends pixels, uses the `RedactedFrame`.

## 4. Blur method

- Expand each box by `REDACTION_PADDING` (default 25%) on every side, clipped to the frame.
- Pixelate the region: divide it into cells so its shorter side has about 8 cells (cell size at least 8 px), and replace each cell with its mean color. Pixelation at this level cannot be reversed by sharpening. Do not use a light Gaussian blur, which can be partly undone.
- Hold the last boxes for `REDACTION_HOLD_FRAMES` sampled frames (default 3) so a detector miss on one frame does not expose a face that was blurred a moment ago.
- Ignore boxes smaller than a minimum size (default 12 px) only if the face is too small to identify; log the count, not the coordinates.
- Apply the blur at full resolution before any downscale for inference or JPEG encoding.

## 5. Fail-closed behavior

| Situation | Behavior |
| --- | --- |
| Face model file missing or fails to load | Run does not start. Error type `redaction-unavailable`. |
| Plate model missing | Use the vehicle-band fallback and record `plate_mode = fallback` on the run. |
| Redaction raises on a frame | Drop the frame. Count it in `frames_failed` with reason `redaction`. |
| More than 5% of frames fail redaction | The run fails. |
| Live source cannot be redacted (for example the first frames fail) | Live run stops and the source shows `degraded`. |
| Any code path tries to save or send an image that is not a `RedactedFrame` | Treated as a bug. A unit test fails the build. |

## 6. What reaches which place

| Destination | Content | Redacted? |
| --- | --- | --- |
| Frame store (`frames/`) | Sampled frame JPEGs | Yes |
| Evidence images | Annotated frames | Yes |
| Verification crops | Candidate crops | Yes |
| API frame endpoints | JPEGs | Yes |
| Live view | JPEG snapshots at the sampling rate | Yes |
| Vision-language model | Crops | Yes |
| Text LLM | Structured text only | n/a |
| Logs | IDs and counts | n/a |

Not redacted, because they are not frames from the pipeline:

- The original uploaded file in simulator mode. It is kept exactly as the user supplied it, so it must be footage the user is entitled to use and, for people, consented. The browser player in simulator mode plays this original.
- Everything else visible in a frame: bodies, clothing, vehicles, signs, and text on screens or documents.

Live mode never stores or serves a raw stream.

## 7. Evaluation

Redaction quality is measured, not assumed.

1. Build a small labeled set from consented team footage and licensed images: frames with faces at several sizes and angles, and frames with vehicles at several distances.
2. Report recall for faces and plates at several size buckets, and the false-positive blur rate.
3. Record failure examples (profile, masked, small, backlit, reflected).
4. Put the table in the README. State the limits plainly.

Target to aim for, then measure: face recall of at least 95% for faces taller than 40 px in good light on the demo footage. If the measured recall is lower, say so.

Keep test images out of the repository unless their license permits redistribution. Do not commit footage of people who did not consent.

## 8. Configuration

| Variable | Default | Meaning |
| --- | --- | --- |
| `FACE_MODEL_PATH` | `/models/yunet.onnx` | Face detector weights, baked into the image |
| `PLATE_MODEL` | `rfdetr-plates` | Plate detector name from the detector registry, or empty for fallback only |
| `PLATE_FALLBACK` | `vehicle_lower_band` | Fallback behavior |
| `REDACTION_PADDING` | `0.25` | Box expansion |
| `REDACTION_HOLD_FRAMES` | `3` | Frames to keep the last boxes |
| `REDACTION_INFERENCE_WIDTH` | `640` | Width for face and plate detection |

## 9. Tests

| Test | Checks |
| --- | --- |
| Blur is applied | After `apply`, pixels inside a scripted box differ from the input and have low detail; pixels outside are unchanged |
| Irreversibility | Variance inside the region is below a threshold; the original region cannot be recovered from the output |
| Type enforcement | Storage, API, and verification functions reject non-`RedactedFrame` input |
| Fail-closed | A fake redactor that raises causes the frame to be dropped, not stored, and counted |
| Hold frames | A box seen at frame N is still blurred at N+1 to N+3 when the detector misses |
| Fallback | Without the plate model, the vehicle lower band is blurred |
| No leakage | Search the data directory after a run: every JPEG passes a check that scripted face regions are blurred |
| Real-model recall | `slow` test on the labeled set; reports recall per bucket |

## 10. Legal and ethical notes

This is not legal advice. Rules about video surveillance, signage, retention, and consent differ by country and by place. Before monitoring a real location, check the rules that apply there, tell people they may be recorded where the law requires it, and keep retention short. Redaction helps with minimization. It does not replace those duties.
