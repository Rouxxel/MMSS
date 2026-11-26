# Evaluation scripts

Task M.10. Scripts that produce the precision, recall and false-alarms-per-hour tables used by backend task B5.12 and the root README. Method: [DETECTION_PIPELINE.md](../../documentation/technical/DETECTION_PIPELINE.md) section 3.2 step 6: evaluate on images the model never saw, ideally CCTV-like viewpoints, and on the team's own negative clips.

## Status

| Part | State |
| --- | --- |
| `metrics.py` (IoU, matching, precision, recall, event grouping, false alarms per hour) | Written and unit tested |
| `evaluate_detector.py` (loads an adapter from `backend/config/detector_bank.json`, runs it on a labeled set or negative clips) | Written, never run against real data |
| A labeled set, negative clips, and detector weights | **Do not exist yet** (M.3, M.9, M.4 to M.7) |

No metric has been measured. Do not put numbers in the README or a model card until this script produces them from a real set.

## Run

Use the backend virtual environment. The script switches into `backend/` itself, because `config/detector_bank.json` and the `models/` directory are relative to it. Pass data paths either absolute or relative to where you start.

```powershell
# from the repository root
backend\venv\Scripts\python.exe ml\eval\evaluate_detector.py --adapter weapons --labeled-dir D:\data\weapons-test --threshold 0.4
backend\venv\Scripts\python.exe ml\eval\evaluate_detector.py --adapter weapons --negative-clips D:\data\negative-clips
```

Inputs:

- `--labeled-dir`: images plus `annotations.json` in COCO format. Category names must be registry class names (`handgun`, `knife`, `flame`, ...). Detections are matched to labels of the same class at `--iou` (default 0.5), one to one, highest confidence first.
- `--negative-clips`: videos with none of the target objects. Frames are sampled at `--sample-fps` (default 5). Detections closer than `--event-gap-seconds` (default 3) count as one false alarm. This counts raw detections above the threshold, without k-of-m confirmation, so it is an upper bound on what operators see.
- `--json-out`: also write the numbers as JSON.

Output is a Markdown table to paste into the model card (`../model_cards/TEMPLATE.md`) and the README. Precision or recall that cannot be computed (no detections, no labels) prints `n/a`, not zero.

Errors (missing directory, no `annotations.json`, adapter not in the bank, adapter without weights) print `error: ...` and exit with code 2. There is no traceback.

## Tests

The metric math and the error paths need no model or dataset:

```powershell
backend\venv\Scripts\python.exe -m pytest ml\eval\tests
```

Requires `pytest` (in `backend/requirements-dev.txt`). Running the script on real data also needs `opencv-python` and the backend dependencies, which are in `backend/venv`.