"""
#############################################################################
### Specialist detector training (skeleton)
###
### @file train_specialist.py
### @author MMSS model track
### @date 2026
#############################################################################

Skeleton for fine-tuning an RF-DETR model for one class group. It only parses
arguments. Training is not implemented because no dataset has been audited or
converted (tasks M.2 and M.3) and no GPU is available (M.4 to M.7). See
documentation/technical/DETECTION_PIPELINE.md section 3.2, steps 4 and 5.
"""

#Native imports
import argparse
import sys
from pathlib import Path
from typing import Optional

GROUPS = ["weapons", "hazards", "signs", "plates"]

"""ARGUMENTS-----------------------------------------------------------"""
def build_parser() -> argparse.ArgumentParser:
    """Command line arguments."""
    parser = argparse.ArgumentParser(description="Fine-tune an RF-DETR specialist detector (not implemented).")
    parser.add_argument("--dataset-dir", type=Path, required=True,
                        help="Dataset directory in COCO or YOLO layout (see ml/datasets/MANIFEST.md).")
    parser.add_argument("--class-group", choices=GROUPS, required=True, help="Detector adapter to train.")
    parser.add_argument("--output-dir", type=Path, required=True, help="Where checkpoint, class list and config go.")
    parser.add_argument("--base-weights", type=Path, default=None,
                        help="Optional starting checkpoint. Default: the pretrained RF-DETR Small or Nano weights.")
    return parser


def train(dataset_dir: Path, class_group: str, output_dir: Path, base_weights: Optional[Path]) -> None:
    """Train one specialist detector. Not implemented."""
    raise NotImplementedError(
        "Training is not implemented. Prerequisites: M.2 (audited, licensed datasets recorded in "
        "ml/datasets/MANIFEST.md) and M.3 (classes mapped to the registry, converted to COCO or YOLO, "
        "split train/validation/test). A GPU is also required (M.4 to M.7)."
    )


def main(argv: Optional[list[str]] = None) -> int:
    """Entry point."""
    args = build_parser().parse_args(argv)
    try:
        train(args.dataset_dir, args.class_group, args.output_dir, args.base_weights)
    except NotImplementedError as exc:
        print(f"error: {exc}", file=sys.stderr)
        return 2
    return 0


if __name__ == "__main__":
    sys.exit(main())