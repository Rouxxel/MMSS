"""
#############################################################################
### Detector evaluation script
###
### @file evaluate_detector.py
### @author MMSS model track
### @date 2026
#############################################################################

Measures one detector adapter from backend/config/detector_bank.json.

- Labeled mode (`--labeled-dir`): a directory of images plus a COCO file `annotations.json`.
  Category names must be registry class names. Prints precision and recall per class.
- Negative mode (`--negative-clips`): a directory of videos that contain none of the target
  classes. Prints detection events per hour (false alarms per hour).

Run from the `backend/` directory so the adapter finds the config and weights (see ml/eval/README.md).
Nothing here trains a model or downloads data.
"""

#Native imports
import argparse
import json
import os
import sys
from collections import defaultdict
from pathlib import Path
from typing import Optional

sys.path.insert(0, str(Path(__file__).resolve().parent))
import metrics  # pylint: disable=wrong-import-position

BACKEND_DIR = Path(__file__).resolve().parents[2] / "backend"
VIDEO_SUFFIXES = {".mp4", ".mov", ".avi", ".mkv", ".webm"}
IMAGE_SUFFIXES = {".jpg", ".jpeg", ".png", ".bmp"}


class EvalError(Exception):
    """A user-facing problem: bad arguments, missing data, unavailable detector."""


"""ARGUMENTS-----------------------------------------------------------"""
def build_parser() -> argparse.ArgumentParser:
    """Command line arguments."""
    parser = argparse.ArgumentParser(description="Measure precision, recall and false alarms per hour of a detector.")
    parser.add_argument("--adapter", required=True, help="Adapter name from detector_bank.json (for example weapons).")
    parser.add_argument("--labeled-dir", type=Path, default=None,
                        help="Directory with images and annotations.json (COCO format).")
    parser.add_argument("--negative-clips", type=Path, default=None,
                        help="Directory of videos without any target object.")
    parser.add_argument("--threshold", type=float, default=0.4, help="Confidence threshold (default 0.4).")
    parser.add_argument("--iou", type=float, default=0.5, help="IoU needed to match a detection to a label.")
    parser.add_argument("--sample-fps", type=float, default=5.0, help="Frames per second read from negative clips.")
    parser.add_argument("--event-gap-seconds", type=float, default=3.0,
                        help="Detections closer than this count as one false alarm event.")
    parser.add_argument("--json-out", type=Path, default=None, help="Also write the results as JSON.")
    return parser


"""DATA LOADING-----------------------------------------------------------"""
def _require_dir(path: Optional[Path], what: str) -> Path:
    if path is None or not path.is_dir():
        raise EvalError(f"{what} not found: {path}. Provide an existing directory. No labeled set or negative "
                        "clips exist in the repository yet (tasks M.3 and M.9 in "
                        "documentation/plans/BACKEND_REMAINING_WORK.md section 6).")
    return path


def load_coco(directory: Path) -> tuple[dict[int, dict], dict[int, list[tuple[str, metrics.Box]]]]:
    """Read `annotations.json`. Returns images by id and (class_name, box) lists by image id."""
    ann_file = directory / "annotations.json"
    if not ann_file.is_file():
        raise EvalError(f"{ann_file} not found. The labeled directory needs a COCO file named annotations.json.")
    try:
        data = json.loads(ann_file.read_text(encoding="utf-8"))
        categories = {c["id"]: c["name"] for c in data["categories"]}
        images = {i["id"]: i for i in data["images"]}
        truths: dict[int, list[tuple[str, metrics.Box]]] = defaultdict(list)
        for ann in data["annotations"]:
            x, y, w, h = ann["bbox"]
            truths[ann["image_id"]].append((categories[ann["category_id"]], (x, y, x + w, y + h)))
    except (KeyError, ValueError, TypeError) as exc:
        raise EvalError(f"{ann_file} is not a valid COCO file ({exc!r}).") from exc
    if not images:
        raise EvalError(f"{ann_file} lists no images.")
    return images, truths


def load_detector(adapter_name: str):
    """Build one adapter through the backend detector bank. Raises EvalError if it cannot run."""
    if not BACKEND_DIR.is_dir():
        raise EvalError(f"Backend directory not found at {BACKEND_DIR}.")
    sys.path.insert(0, str(BACKEND_DIR))
    os.chdir(BACKEND_DIR)  # detector_bank.json and the models directory are relative to backend/
    try:
        from src.perception.bank import build_bank  # pylint: disable=import-outside-toplevel
    except ImportError as exc:
        raise EvalError(f"Cannot import the backend ({exc}). Use the backend virtual environment "
                        "(backend/venv/Scripts/python.exe).") from exc
    bank = build_bank(only=[adapter_name])
    if not bank.adapters:
        raise EvalError(f"Adapter '{adapter_name}' is not listed in backend/config/detector_bank.json.")
    adapter = bank.adapters[0]
    if not adapter.available:
        raise EvalError(f"Adapter '{adapter_name}' is unavailable: {adapter.reason}. Weights are not installed.")
    return adapter


"""EVALUATION-----------------------------------------------------------"""
def evaluate_labeled(adapter, directory: Path, threshold: float, iou_threshold: float) -> dict[str, metrics.Counts]:
    """Per-class counts over a labeled image set."""
    import cv2  # pylint: disable=import-outside-toplevel
    images, truths = load_coco(directory)
    totals: dict[str, metrics.Counts] = defaultdict(metrics.Counts)
    for image_id, info in images.items():
        path = directory / info["file_name"]
        frame = cv2.imread(str(path))
        if frame is None:
            raise EvalError(f"Cannot read image {path}.")
        detections: dict[str, list[tuple[metrics.Box, float]]] = defaultdict(list)
        for det in adapter.detect(frame, image_id, threshold):
            b = det.box
            detections[det.class_name].append(((b.x1, b.y1, b.x2, b.y2), det.confidence))
        labeled: dict[str, list[metrics.Box]] = defaultdict(list)
        for name, box in truths.get(image_id, []):
            labeled[name].append(box)
        for name in set(detections) | set(labeled):
            totals[name] = totals[name] + metrics.match_detections(
                detections.get(name, []), labeled.get(name, []), iou_threshold, threshold)
    return dict(totals)


def evaluate_negative(adapter, directory: Path, threshold: float, sample_fps: float, gap_seconds: float) -> dict:
    """False alarm events per hour over videos with no target objects. Counts raw detections (no k-of-m)."""
    import cv2  # pylint: disable=import-outside-toplevel
    clips = sorted(p for p in directory.iterdir() if p.suffix.lower() in VIDEO_SUFFIXES)
    if not clips:
        raise EvalError(f"No video files ({', '.join(sorted(VIDEO_SUFFIXES))}) in {directory}.")
    events = 0
    observed = 0.0
    for clip in clips:
        cap = cv2.VideoCapture(str(clip))
        if not cap.isOpened():
            raise EvalError(f"Cannot open video {clip}.")
        fps = cap.get(cv2.CAP_PROP_FPS) or 0.0
        if fps <= 0:
            raise EvalError(f"Video {clip} reports no frame rate.")
        step = max(1, round(fps / sample_fps))
        hit_times: list[float] = []
        index = 0
        sampled = 0
        while True:
            ok, frame = cap.read()
            if not ok:
                break
            if index % step == 0:
                sampled += 1
                if adapter.detect(frame, index, threshold):
                    hit_times.append(index / fps)
            index += 1
        cap.release()
        events += metrics.group_events(hit_times, gap_seconds)
        observed += sampled * step / fps
    return {"clips": len(clips), "observed_seconds": observed, "events": events,
            "false_alarms_per_hour": metrics.false_alarms_per_hour(events, observed)}


"""REPORT-----------------------------------------------------------"""
def render_report(adapter_name: str, threshold: float, labeled: Optional[dict[str, metrics.Counts]],
                  negative: Optional[dict]) -> str:
    """Markdown tables for the README and the model card."""
    lines = [f"Adapter: {adapter_name}, confidence threshold {threshold}", ""]
    if labeled is not None:
        lines += ["| Class | TP | FP | FN | Precision | Recall |", "| --- | --- | --- | --- | --- | --- |"]
        for name in sorted(labeled):
            c = labeled[name]
            lines.append(f"| {name} | {c.tp} | {c.fp} | {c.fn} | {metrics.format_rate(metrics.precision(c))} | "
                         f"{metrics.format_rate(metrics.recall(c))} |")
        lines.append("")
    if negative is not None:
        lines.append(f"False alarms per hour: {metrics.format_rate(negative['false_alarms_per_hour'])} "
                     f"({negative['events']} events over {negative['observed_seconds'] / 3600:.3f} h, "
                     f"{negative['clips']} clips)")
    return "\n".join(lines)


def main(argv: Optional[list[str]] = None) -> int:
    """Entry point. Returns 2 on user-facing errors."""
    args = build_parser().parse_args(argv)
    try:
        if args.labeled_dir is None and args.negative_clips is None:
            raise EvalError("Give --labeled-dir, --negative-clips, or both.")
        labeled_dir = _require_dir(args.labeled_dir, "Labeled directory") if args.labeled_dir else None
        negative_dir = _require_dir(args.negative_clips, "Negative clips directory") if args.negative_clips else None
        json_out = args.json_out.resolve() if args.json_out else None  # chdir happens in load_detector
        labeled_dir = labeled_dir.resolve() if labeled_dir else None
        negative_dir = negative_dir.resolve() if negative_dir else None
        adapter = load_detector(args.adapter)
        labeled = evaluate_labeled(adapter, labeled_dir, args.threshold, args.iou) if labeled_dir else None
        negative = (evaluate_negative(adapter, negative_dir, args.threshold, args.sample_fps, args.event_gap_seconds)
                    if negative_dir else None)
    except EvalError as exc:
        print(f"error: {exc}", file=sys.stderr)
        return 2
    print(render_report(args.adapter, args.threshold, labeled, negative))
    if json_out:
        payload = {"adapter": args.adapter, "threshold": args.threshold,
                   "labeled": {k: vars(v) for k, v in (labeled or {}).items()}, "negative": negative}
        json_out.write_text(json.dumps(payload, indent=2), encoding="utf-8")
    return 0


if __name__ == "__main__":
    sys.exit(main())