# MMSS model track (`ml/`)

This folder holds everything needed to find datasets, fine-tune, evaluate and document the specialist detectors. Design background: [DETECTION_PIPELINE.md](../documentation/technical/DETECTION_PIPELINE.md) section 3 (detector bank), 3.1 (what is pretrained), 3.2 (training plan), 4 (class registry) and 9 (detector family and licenses).

## Status: nothing has been trained yet

Only the scaffold exists. There are no datasets, no weights, no metrics and no model cards in this folder. Person, animal and vehicle detection work today from the pretrained COCO model (RF-DETR Nano) and do not need this track.

Classes that still need weights (names from the class registry, `backend/src/models/registry.py`):

| Group | Needed by adapter | Notes |
| --- | --- | --- |
| `firearm_candidate` (`handgun`, `long_gun`) | `weapons` | No pretrained source |
| `bladed_candidate` (`knife`, `other_blade`) | `weapons` | COCO `knife` is weak at CCTV distance |
| `blunt_candidate` (`bat`, `club`, `hammer`, `crowbar`) | `weapons` | COCO `baseball bat` only |
| `fire` (`flame`), `smoke` | `hazards` | No pretrained source |
| `hazard_label` (11 classes) | `signs` | No pretrained source |
| `hazard_host` (`drum`, `gas_cylinder`, `cabinet`, `container`, `tank`, `door`, `vehicle`) | `signs` | Only `vehicle` is partly covered |
| License plate (redaction, not a registry group) | plate detector | Fallback (blur lower band of vehicle boxes) is used until a model exists |

A class is shown as available only when it has measured metrics (see `.kiro/steering/ai-safety.md`). Faces and plates are never detections.

## Blocking facts

1. **No GPU access.** Training is not practical on CPU. A free notebook GPU or a rented GPU is needed.
2. **No licensed or consented datasets are secured.** None has been audited. Reject unclear license terms. Do not train on anything that cannot be listed in `datasets/MANIFEST.md`.

Also open: who owns this track (PRD OQ-7, suggested owner: frontend, unconfirmed).

## Layout

| Path | Purpose |
| --- | --- |
| `datasets/MANIFEST.md` | One row per audited dataset: license, classes, size, redistribution |
| `train/` | RF-DETR fine-tuning scripts per class group (skeleton only) |
| `eval/` | Precision, recall and false-alarms-per-hour scripts (metric math and unit tests are real) |
| `model_cards/TEMPLATE.md` | Model card template. One card per published weight file |

Weights and datasets are never committed. Weights are published elsewhere with a SHA-256 hash and fetched by `backend/scripts/download_weights.py`.

## Task map

See `documentation/plans/BACKEND_REMAINING_WORK.md` section 6 (M.1 to M.11). M.1 and M.10 are scaffolded. M.2 to M.9 and M.11 need a GPU, licensed or consented datasets, and an owner.