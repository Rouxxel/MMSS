---
name: mmss-specialist-detection
description: "How to build and evaluate the MMSS specialist detectors for weapon-like objects (firearm, bladed, blunt), fire, smoke, hazard labels, and hazard host objects. Use when auditing datasets and licenses, mapping classes to the registry, fine-tuning RF-DETR, choosing thresholds, measuring precision, recall, and false alarms per hour, writing the weapons, hazards, or signs adapters, k-of-m confirmation, hazard-to-host association, person-gated crops, or deciding what to enable at gate G2."
---

# Specialist detection

Design: `documentation/technical/DETECTION_PIPELINE.md`. Safety: `.kiro/steering/ai-safety.md`. Policy: `priority_for` in `src/incidents/policy.py`.

The honest starting point: no permissive pretrained weights were confirmed for firearms, bladed or blunt objects, fire, smoke, hazard labels, hosts, or plates. Person, animal, and vehicle work from the pretrained COCO model. Everything else needs data and training. A class is available only when it has measured metrics.

## Class registry

One file maps each group to its allowed `class_name` values (see DETECTION_PIPELINE section 4). Both training and runtime use it.

- Groups for weapon-like objects end in `_candidate`. That naming is part of the contract.
- Faces and plates are not in the registry. They cannot become detections.
- Adding a class means editing the registry, the contract tests, the label table in the frontend, and the policy table if it affects priority. Do these in one change.

## Dataset audit (do this before training)

For each candidate dataset fill one row in `ml/datasets/MANIFEST.md`:

| Field | Notes |
| --- | --- |
| Name and link | |
| License | Exact name and version |
| Allows our use | Training and deriving weights |
| Allows redistributing derived weights | Needed because the Docker build downloads them |
| Classes and counts | |
| Image sources | Mixed web sources often have unclear rights. Prefer datasets with a clear license. |
| People in images | Privacy note. Faces appear in many images. We never store them from our own runs. |
| Decision | Use, partial use, reject |

Reject unclear terms. Do not train on anything you cannot list. Synthetic datasets can fill gaps, but check their terms too.

## Mapping and conversion

1. Map source class names to registry names (many-to-one is fine; for example `pistol` and `revolver` to `handgun`).
2. Drop classes outside the registry.
3. Convert to COCO JSON or YOLO text format. RF-DETR auto-detects the format from the folder layout.
4. Split by source, not randomly, so near-duplicates do not leak between train and test.
5. Add hard negatives: umbrellas, tools, phones, brooms, steam, fog, orange lights, ordinary signs. They reduce false alarms.
6. Keep a CCTV-like test split (high camera angle, small objects, low light) separate from everything else.

## Training with RF-DETR

Run on a GPU (a free notebook GPU or a rented one). CPU training is not practical.

```python
from rfdetr import RFDETRSmall           # start small; Nano for speed

model = RFDETRSmall()
model.train(dataset_dir="/path/to/dataset", epochs=..., batch_size=..., ...)
```

- Check the training documentation for the current parameter names and defaults before relying on the call above.
- Train one model per adapter: `weapons`, `hazards` (fire and smoke), `signs` (hazard labels and hosts), and the plate detector.
- Save the best checkpoint, the class list, and the training config next to it.
- Write a model card: training data with licenses, class list, input size, metrics, known failures, date, and code version.
- Publish weights somewhere the Docker build can download from. Record the URL and SHA-256 in `scripts/download_weights.py`. Do not commit weights.
- If the team chooses Ultralytics YOLO instead (decision OD-1), the dataset work is the same. The runtime adapter and the repository license change.

## Evaluation (the numbers go in the README)

Report on the held-out CCTV-like split:

| Metric | How |
| --- | --- |
| Precision and recall per class | At IoU 0.5 and at the chosen runtime threshold |
| Average precision per class | For choosing the model, not for marketing |
| False alarms per hour | Run the full pipeline (including k-of-m confirmation) on hours of negative footage and count confirmed candidates |
| Size sensitivity | Recall by object height in pixels |
| Latency | Milliseconds per frame on the demo laptop |

Choose each threshold from the precision-recall curve to reach a false alarm rate the team can live with. Write down the choice and the numbers.

Decision at gate G2, per class:

| Result | Action |
| --- | --- |
| Metrics acceptable | Enable in `detector_bank.json`, publish numbers |
| Weak but usable as a candidate with verification | Enable with a high threshold and an on-screen caution |
| Weak | Leave `available = false`. The UI shows "No weights installed" or "Not enough accuracy". |

If a class stays unavailable, the demo uses scripted detections for it and says so.

## Adapters

```python
class WeaponsAdapter(Detector):
    name = "weapons"
    groups = ("firearm_candidate", "bladed_candidate", "blunt_candidate")
    def __init__(self, cfg):
        self.available = Path(cfg.weights).exists()
        self.model = RFDETRSmall(pretrain_weights=str(cfg.weights)) if self.available else None
```

- Check the loading parameter names in the installed `rfdetr` version (the example is a sketch).
- A missing weights file sets `available = False`. It never raises.
- Run schedules come from `config/detector_bank.json`: weapons every sampled frame, hazards every 2nd, signs about every 5 seconds.
- Person-gated mode for small objects: crop each person box with padding, upscale to the model input, detect, map boxes back to the full frame. It is cheaper when few people are present and better for small objects. Fall back to full-frame mode when many people are present.
- Per-class thresholds come from config. The run can override per group.

## k-of-m confirmation (pure, `src/perception/confirmation.py`)

```python
class Confirmer:
    def __init__(self, k: int = 3, m: int = 5, clear_after_seconds: float = 3.0):
        self.k, self.m, self.clear_after = k, m, clear_after_seconds
        self._hits: dict[str, deque[bool]] = {}
        self._last_seen: dict[str, float] = {}
        self._confirmed: set[str] = set()

    def update(self, key: str, seen: bool, ts: float) -> list[str]:
        h = self._hits.setdefault(key, deque(maxlen=self.m))
        h.append(seen)
        if seen:
            self._last_seen[key] = ts
        events = []
        if key not in self._confirmed and sum(h) >= self.k:
            self._confirmed.add(key); events.append("candidate_detected")
        if key in self._confirmed and not seen and ts - self._last_seen.get(key, ts) >= self.clear_after:
            self._confirmed.discard(key); events.append("candidate_cleared")
        return events
```

- `key` is `group:track_id` for moving groups and a spatial key (rounded box center) for static groups.
- Property P-16: a candidate exists only after at least `k` hits inside some window of `m` frames.
- Static groups use overlap (IoU above a threshold) across frames to keep the same key.

## Association (pure, `src/perception/association.py`)

```python
def inside_share(inner: Box, outer: Box) -> float:
    ix1, iy1 = max(inner.x1, outer.x1), max(inner.y1, outer.y1)
    ix2, iy2 = min(inner.x2, outer.x2), min(inner.y2, outer.y2)
    inter = max(0.0, ix2 - ix1) * max(0.0, iy2 - iy1)
    area = (inner.x2 - inner.x1) * (inner.y2 - inner.y1)
    return inter / area if area > 0 else 0.0

def attach(label: Box, hosts: list[Detection], min_share: float = 0.6) -> Detection | None:
    best = max(hosts, key=lambda h: (inside_share(label, h.box), h.confidence), default=None)
    return best if best and inside_share(label, best.box) >= min_share else None
```

- Property P-17: `attached_to` is set only when the share is at least 0.6, and it is the host with the highest share.
- Weapon-like overlap: if the candidate box overlaps a person box by IoU above a small threshold, record `overlaps_track_id`. It is a position fact. Wording: "overlaps the box of anonymous track #17". Never "held by", "carried by", or "armed".

## Wording

- Titles: "Possible firearm-like object", "Possible bladed object", "Possible blunt object", "Flame-like region", "Smoke-like region", "Hazard label: radioactive on drum".
- No prohibited terms in titles, templates, prompts, or fixtures (including test data that renders in the UI).
- Run `mmss-safety-review` on every new label and template.

## Tests

- Scripted `FakeDetector` scenarios S-11 to S-18 (no weights needed).
- P-16, P-17, P-18 (policy totality).
- Adapter availability: missing weights give `available = false` and the bank still runs.
- Schedules: an adapter with `every_n_frames = 5` runs on frames 0, 5, 10.
- Real-model smoke tests are `slow` and skip when weights are absent.

## Pitfalls

- Training on frames from the same video that you test on.
- Reporting average precision without a false-alarm rate.
- Enabling a class "because it looks fine on three clips".
- Letting a dataset's class names leak into the UI. Use registry names and the label table.
- Forgetting hard negatives, which drive most false alarms.
