---
name: mmss-video-overlay
description: "How to build the MMSS video player overlay and zone editor. Use when writing the DetectionOverlay canvas, syncing boxes to playback with requestVideoFrameCallback, binary-search frame lookup and stale cutoff, window prefetching, letterbox-aware coordinate transforms in lib/geometry.ts, the click-to-draw polygon ZoneEditor, seek-to-timestamp, or fast-check tests for coordinate math."
---

# Video overlay and zone editor

Algorithm: `documentation/technical/ARCHITECTURE.md` section 10.3. Detection API: `documentation/technical/API.md` section 4.5. Tests: P-9 in `documentation/quality/TESTING_STRATEGY.md`.

Three coordinate spaces:

| Space | Used for |
| --- | --- |
| Video pixels | Detection boxes from the API (source resolution) |
| Display pixels | Where things are drawn inside the player element |
| Normalized `[0, 1]` | Zone polygons stored by the backend |

## `lib/geometry.ts` (pure, no DOM)

```ts
export type Fit = { scale: number; offsetX: number; offsetY: number; width: number; height: number };

// object-fit: contain
export function fitContain(videoW: number, videoH: number, boxW: number, boxH: number): Fit {
  const scale = Math.min(boxW / videoW, boxH / videoH);
  const width = videoW * scale;
  const height = videoH * scale;
  return { scale, width, height, offsetX: (boxW - width) / 2, offsetY: (boxH - height) / 2 };
}

export const videoToDisplay = (x: number, y: number, f: Fit) => ({ x: f.offsetX + x * f.scale, y: f.offsetY + y * f.scale });
export const displayToVideo = (x: number, y: number, f: Fit) => ({ x: (x - f.offsetX) / f.scale, y: (y - f.offsetY) / f.scale });
export const normalizedToVideo = (nx: number, ny: number, vw: number, vh: number) => ({ x: nx * vw, y: ny * vh });
export const videoToNormalized = (x: number, y: number, vw: number, vh: number) => ({ x: x / vw, y: y / vh });
export const clamp01 = (v: number) => Math.min(1, Math.max(0, v));
```

- Use `video.videoWidth` and `video.videoHeight` for the video size (they exist after `loadedmetadata`), and the element's `clientWidth/clientHeight` for the box.
- Clicks outside the letterboxed video area (in the black bars) are ignored by the editor.
- Property tests: for any resolution and container size, `displayToVideo(videoToDisplay(p))` returns `p` within 1e-9; normalized round trips the same way; the fitted rectangle never exceeds the box.

## Canvas setup

- Absolutely position the canvas over the `<video>` with the same size. Set `pointer-events: none` for the detection overlay. The zone editor uses a separate interactive layer or enables pointer events only while editing.
- Handle device pixel ratio: set `canvas.width = cssWidth * dpr`, `canvas.height = cssHeight * dpr`, then `ctx.scale(dpr, dpr)` so you draw in CSS pixels.
- Use a `ResizeObserver` on the player container to resize and redraw.
- Mark the canvas `aria-hidden="true"`. The event timeline and incident list are the accessible equivalents.

## Frame lookup and stale cutoff

Frames for a window arrive sorted by timestamp. Binary search for the last frame with `timestamp <= t`:

```ts
export function latestFrameAtOrBefore<T extends { video_timestamp_seconds: number }>(frames: T[], t: number): T | null {
  let lo = 0, hi = frames.length - 1, ans = -1;
  while (lo <= hi) {
    const mid = (lo + hi) >> 1;
    if (frames[mid].video_timestamp_seconds <= t) { ans = mid; lo = mid + 1; } else { hi = mid - 1; }
  }
  return ans === -1 ? null : frames[ans];
}

export function visibleFrame<T extends { video_timestamp_seconds: number }>(frames: T[], t: number, samplingFps: number): T | null {
  const f = latestFrameAtOrBefore(frames, t);
  return f && t - f.video_timestamp_seconds <= 1.5 / samplingFps ? f : null;   // else draw nothing
}
```

- Test with fast-check against a linear scan.
- Frames with no detections are present in the data (empty list). That is how you know a frame was analyzed. Draw nothing for them, and do not fall back to an older frame.

## Sync loop

```ts
useEffect(() => {
  const video = videoRef.current;
  if (!video) return;
  let handle = 0;
  const draw = (t: number) => { /* find frame, clear, draw */ };

  if ("requestVideoFrameCallback" in video) {
    const loop = (_now: number, meta: VideoFrameCallbackMetadata) => {
      draw(meta.mediaTime);
      handle = video.requestVideoFrameCallback(loop);
    };
    handle = video.requestVideoFrameCallback(loop);
    return () => video.cancelVideoFrameCallback(handle);
  }
  const tick = () => { draw(video.currentTime); handle = requestAnimationFrame(tick); };
  handle = requestAnimationFrame(tick);
  return () => cancelAnimationFrame(handle);
}, [/* run, frames ref */]);
```

- Also redraw on `seeked` and `loadeddata` so a paused video shows boxes for its current frame.
- Keep frames in a ref. Do not put per-frame data in React state; that re-renders the tree 30 times a second.
- `meta.mediaTime` is the presented frame's time. Prefer it over `currentTime`.

## Loading windows

- Request windows of up to 60 s: `from_seconds`, `to_seconds` (API limit). Start with `[floor(t / 30) * 30, +30]`.
- When the playhead is within 5 s of the loaded window's end, prefetch the next window. Do not request a window that is already loading or loaded (keep a map keyed by window start).
- On seek outside the loaded range, load that window and draw nothing until it arrives.
- While a run is still processing, windows near the end can be incomplete. Refetch the current window when the run finishes.

## Drawing rules

- Boxes: 2 px stroke. Label `#17` (track ID) on a filled chip with enough contrast. Never other words next to a track.
- Zone: semi-transparent fill, dashed outline, name label.
- Use more than color to separate things if you add states (line style or label text). Overlay can be toggled; remember the toggle in component state.

## Zone editor (`features/workspace/ZoneEditor`)

Active only when the video is paused and "Edit zone" is on.

- Click inside the video area: add a point (normalized, clamped).
- Pointer down on a point (hit radius about 8 px) then drag: move it. Pointer move uses the same transforms.
- Select a point and press `Delete` or `Backspace`: remove it. Arrow keys nudge the selected point by 1 px (shift for 10).
- Minimum 3 and maximum 32 points. Disable Save below 3.
- "Close" is implicit: the polygon is always drawn closed.
- Show an instant warning for an obvious self-intersection using a small segment intersection helper, but treat the backend `zone-invalid` response as the authority and show its `detail` inline.
- Undo for the last action is a nice-to-have; skip it if time is short.
- Make the editor operable without a mouse: focusable point handles, visible focus ring, and a text list of points with numeric inputs as a fallback.
- Save sends normalized points to `PUT /zones` along with the rules from `ZoneRulesPanel`.

Seek helper used by the timeline and evidence frames:

```ts
export function seekTo(video: HTMLVideoElement, seconds: number) {
  video.currentTime = Math.min(Math.max(0, seconds), video.duration || seconds);
}
```

## Tests

- `lib/geometry.test.ts`: round trips (fast-check), letterbox for wide and tall videos, clicks in the bars are rejected.
- `latestFrameAtOrBefore`: property test against a linear scan, plus stale cutoff cases.
- Drawing: keep the geometry and label placement in pure functions and test those. Canvas calls themselves are not implemented in jsdom, so mock `getContext` or skip them.
- Zone editor: add, move, remove, minimum points, keyboard removal.

## Pitfalls

- Using the element's CSS size as the video size.
- Forgetting letterbox offsets, which shifts every box.
- Drawing before `loadedmetadata`, when `videoWidth` is 0.
- Re-creating the video element on each render, which resets playback.
- Trusting the client-side intersection check over the backend.

## v0.2 additions

- **Many classes:** the overlay draws every group in the loaded frame, filtered by the legend toggles. Each box label is `Class label #id confidence`, for example `Possible bladed object 0.71`. Text is always drawn. Color is a second cue, never the only one.
- **Label table:** take labels from `features/classes/labels.ts`. Do not build label text from raw `class_name` values.
- **Draw order:** zone, vehicles, animals, people, hazard labels and hosts, then candidates on top.
- **Hazard host:** when a detection has `attached_to`, draw the host box with a thin dashed outline and a short link line to the label box. The label text includes "on drum" (host class).
- **Unavailable groups:** never draw them and show them as unavailable in the legend.
- **Live mode:** the server draws boxes on the redacted JPEG, so the canvas overlay is not used. The zone editor works on a paused file video only. For live sessions the zone is edited before the run starts, on a redacted preview frame from `/api/sessions/{id}/preview-frame`.
- **Performance:** many boxes per frame is fine. Do not store per-frame data in React state. Re-draw from a ref.
- **Tests:** legend toggles filter the drawn set, label text is present for every group, host link drawn only when `attached_to` is set.
