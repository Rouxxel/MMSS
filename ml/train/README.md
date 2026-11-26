# Training scripts

Holds RF-DETR fine-tuning scripts, one per class group, following [DETECTION_PIPELINE.md](../../documentation/technical/DETECTION_PIPELINE.md) section 3.2:

- Step 4: convert datasets to COCO or YOLO layout. RF-DETR detects the format from the folder layout of the directory passed to its training call.
- Step 5: train on a GPU, starting with the Nano or Small variant. Check the current RF-DETR training documentation for exact parameter names.

Planned scripts and the adapters they feed (`backend/config/detector_bank.json`): `weapons`, `hazards` (fire and smoke), `signs` (hazard labels and hosts), plus the plate detector.

## Status

These scripts are **not written yet**. There is no dataset to point them at (tasks M.2 and M.3) and no GPU (M.4 to M.7). `train_specialist.py` is a skeleton that parses arguments and then raises `NotImplementedError`.

Outputs of a real training run (checkpoint, class list JSON, training config) are not committed. They are published with a model card (`../model_cards/TEMPLATE.md`).