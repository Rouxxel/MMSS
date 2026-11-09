"""
#############################################################################
### Detector benchmark
###
### @file benchmark_detector.py
### @author Sebastian Russo
### @date 2026
#############################################################################

Times RF-DETR variants at several inference widths on CPU, with and without the
redaction stage, and prints a markdown table for TECH_STACK.md. Use a real frame from
a clip (`--video`) when you have one; noise images are used otherwise (timing does not
depend much on content, detections do).

Run from backend/:
    python scripts/benchmark_detector.py --models rfdetr-nano rfdetr-small --widths 640 960
Weights are looked up in MODELS_DIR (default models/): rf-detr-nano.pth, rf-detr-small.pth.
"""

#Native imports
import argparse
import statistics
import sys
import time
from pathlib import Path

BACKEND_DIR = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(BACKEND_DIR))

#Third-party imports
import cv2  # noqa: E402  pylint: disable=wrong-import-position
import numpy as np  # noqa: E402  pylint: disable=wrong-import-position

#Other files imports
from src.core_specs.configuration.settings import get_settings  # noqa: E402  pylint: disable=wrong-import-position
from src.models.enums import ObjectGroup  # noqa: E402  pylint: disable=wrong-import-position
from src.perception.rfdetr_adapter import RFDetrCocoAdapter  # noqa: E402  pylint: disable=wrong-import-position
from src.redaction.factory import build_redactor, face_model_available  # noqa: E402  pylint: disable=wrong-import-position
from src.video.source import Frame  # noqa: E402  pylint: disable=wrong-import-position

WEIGHT_FILES = {"rfdetr-nano": "rf-detr-nano.pth", "rfdetr-small": "rf-detr-small.pth"}
GROUPS = [ObjectGroup.PERSON, ObjectGroup.ANIMAL, ObjectGroup.VEHICLE]


def load_frame(video: str | None) -> np.ndarray:
    """A 1080p test frame: the first frame of ``video`` or noise."""
    if video:
        cap = cv2.VideoCapture(video)
        ok, frame = cap.read()
        cap.release()
        if ok:
            return frame
    return np.random.default_rng(0).integers(0, 255, (1080, 1920, 3), dtype=np.uint8)


def timed(fn, frames: int) -> tuple[float, float]:
    """Median and p95 milliseconds of ``fn`` over ``frames`` calls (after 3 warm-up calls)."""
    for _ in range(3):
        fn()
    times = []
    for _ in range(frames):
        start = time.perf_counter()
        fn()
        times.append((time.perf_counter() - start) * 1000.0)
    times.sort()
    return statistics.median(times), times[max(0, int(len(times) * 0.95) - 1)]


def main() -> None:
    """Print the markdown table."""
    parser = argparse.ArgumentParser(description="Benchmark detector variants on CPU")
    parser.add_argument("--models", nargs="+", default=["rfdetr-nano"])
    parser.add_argument("--widths", nargs="+", type=int, default=[640, 960])
    parser.add_argument("--frames", type=int, default=20)
    parser.add_argument("--video", default=None)
    args = parser.parse_args()
    image = load_frame(args.video)
    redactor = build_redactor() if face_model_available() else None
    models_dir = Path(get_settings().models_dir)
    print("| Model | Width | Detector only (ms, median / p95) | Detector + redaction (ms) | Frames per second |")
    print("| --- | --- | --- | --- | --- |")
    for model in args.models:
        weights = models_dir / WEIGHT_FILES[model]
        if not weights.is_file():
            print(f"| {model} | - | weights not found ({weights}) | - | - |")
            continue
        for width in args.widths:
            adapter = RFDetrCocoAdapter("general", model, weights, GROUPS, inference_max_width=width)
            median, p95 = timed(lambda: adapter.detect(image, 0, 0.4), args.frames)
            if redactor is not None:
                both_median, _ = timed(
                    lambda: (adapter.detect(image, 0, 0.4), redactor.apply(Frame(0, 0.0, image))), args.frames)
            else:
                both_median = float("nan")
            print(f"| {model} | {width} | {median:.0f} / {p95:.0f} | {both_median:.0f} | {1000.0 / both_median:.1f} |")


if __name__ == "__main__":
    main()
