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

In simulator mode the uploaded file is redacted before it is kept (section 6.1). The frames the analysis pipeline reads therefore come from the redacted video and are redacted a second time on the way in.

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

Not redacted, because they are not faces or plates:

- Everything else visible in a frame: bodies, clothing, vehicles, signs, and text on screens or documents.

Live mode never stores or serves a raw stream.

### 6.1 Uploaded video (simulator mode)

No unredacted video is kept at rest. The stored video of a session is a redacted copy, not the upload.

1. The upload is validated and written to `sessions/{id}/video/original.upload`. The `Video` record gets `status = preparing` and a `prepare_video` job is queued.
2. The worker's `prepare_video` job decodes **every** frame of the upload (not only the sampled ones), redacts it with the same redactor as the analysis pipeline, and writes the result as WebM/VP8 (`video/webm`, codec `VP80`) to `sessions/{id}/video/redacted.webm`. Vehicle boxes for the plate fallback come from the `general` detector, run on the raw frame in memory every 0.5 s of video and held in between. The output is written to a temporary file, checked (readable, same frame count, duration within one frame) and only then renamed into place.
3. On success the record becomes `ready`, with `content_type = video/webm` and codec `VP80`. On any failure it becomes `failed` with a fixed label in `preparation_error` (`redaction_unavailable`, `redaction_failed`, `transcode_failed` or `preparation_failed`), and any partial output is deleted. Fail closed: without the face model nothing is written.
4. The raw upload is **always deleted** when the job ends, whether it succeeded or failed. If the worker dies mid-job, the stale-job sweep marks the video `failed` (label `stale`) and deletes the raw upload too. The raw upload therefore exists on disk only between the upload and the end of preparation.
5. Playback, analysis, frame previews and evidence all read only `redacted.webm`. Until the video is `ready`, starting a run and streaming the video answer `409 video-not-ready`.

The upload must still be footage the user is entitled to use and, for people, consented: it is processed on this machine before it is redacted.

Trade-off: detection in file mode now runs on frames whose faces and plates are already pixelated. The effect on detection quality has not been measured yet.

## 7. Evaluation

Redaction quality is measured, not assumed.

1. Build a small labeled set from consented team footage and licensed images: frames with faces at several sizes and angles, and frames with vehicles at several distances.
2. Report recall for faces and plates at several size buckets, and the false-positive blur rate.
3. Record failure examples (profile, masked, small, backlit, reflected).
4. Put the table in the README. State the limits plainly.

Target to aim for, then measure: face recall of at least 95% for faces taller than 40 px in good light on the demo footage. If the measured recall is lower, say so.

Keep test images out of the repository unless their license permits redistribution. Do not commit footage of people who did not consent.

### 7.1 Status after Phase 8 (what was measured and what was not)

**Not measured: recall on a labeled set.** No labeled, consented or licensed face set exists in the repository, so the 95% target above is **unverified**. Task B8.2 stays open until the team provides one (see "Open items" at the end of this section).

**Measured on the development crowd clip** (`people-walking.mp4`, 1920x1080, top-down, mostly tiny faces; not a labeled set, so these are counts, not recall):

| Face detector setting | Faces found on 8 sample frames | Median time per 1080p frame |
| --- | --- | --- |
| Width 640, score 0.5 (the original setting) | 3 | 8 ms |
| Width 960, score 0.5 | 34 | 17 ms |
| Width 1280, score 0.5 | 75 | 31 ms |
| Width 1920, score 0.5 | 98 | 71 ms |
| Width 1280, score 0.3 (**current default**) | 107 boxes over 6 frames | 47 ms |
| Width 1920, score 0.3 | 123 boxes over 6 frames | 83 ms |

- The original setting blurred almost nothing on this clip. This was found by the Phase 8 scan of stored frames and fixed by raising the width and lowering the score.
- With the current defaults, the pipeline blurs 1118 faces in the 69 sampled frames of the clip. The blurred area per frame stays below 0.3% of the frame, so the extra blur is cheap.
- **Guarantee that is tested** (`slow` test `test_every_face_visible_in_the_output_image_lies_inside_a_blurred_area`): every face that a detector finds in the *unblurred* 1280 px version of six frames (the largest size that is stored or served) lies inside an area the redactor blurs. Zero misses. This is a statement about this clip and this detector family, not about faces in general.
- **Limits.** Faces smaller than 8 px at inference width are ignored by design. Profile, masked, backlit and reflected faces were not examined. Plates have only the fallback (the lower band of vehicle boxes) and no measurement at all.
- **The stored-frame scan** (`scripts/scan_stored_frames.py`) re-detects pixelated blocks as faces, so it flags most frames even when the blur is correct. It is a tripwire for a skipped blur, not proof (see the script header).
- **Uploaded video.** At the time of this measurement the original upload was kept unredacted for playback. This has since changed: the upload is replaced by a redacted WebM and deleted (section 6.1), so the stored video is redacted like every other stored image. Live mode never stores raw frames.

**Open items** (need the team): a labeled set to measure recall per face size; a plate dataset and model; a frame-by-frame check of the demo recording for unblurred faces before it is published.

## 8. Configuration

| Variable | Default | Meaning |
| --- | --- | --- |
| `FACE_MODEL_PATH` | `/models/yunet.onnx` | Face detector weights, baked into the image |
| `PLATE_MODEL` | (empty) | Plate detector name from the detector registry; empty (the default) uses the fallback only. No plate model is shipped. |
| `PLATE_FALLBACK` | `vehicle_lower_band` | Fallback behavior |
| `REDACTION_PADDING` | `0.25` | Box expansion |
| `REDACTION_HOLD_FRAMES` | `3` | Frames to keep the last boxes |
| `REDACTION_INFERENCE_WIDTH` | `1280` | Width the face detector sees. Equal to the largest stored or served frame. 640 missed most small faces (section 7.1). |
| `REDACTION_FACE_SCORE` | `0.3` | Lowest face score that is blurred. Lower blurs more spots and misses fewer faces. |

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
