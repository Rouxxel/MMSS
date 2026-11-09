"""
#############################################################################
### Redaction benchmark
###
### @file benchmark_redaction.py
### @author Sebastian Russo
### @date 2026
#############################################################################

Measures the time per frame of the production redactor (YuNet face detection plus
pixelation) at several resolutions, on noise images. Record the numbers in the
README. The detector budget comparison (NFR-13: redaction at most 25% of the
per-frame cost) is made once the detector bank exists (Phase 3).

Run from backend/:  python scripts/benchmark_redaction.py [--frames 60]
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
import numpy as np  # noqa: E402  pylint: disable=wrong-import-position

#Other files imports
from src.redaction.factory import build_redactor  # noqa: E402  pylint: disable=wrong-import-position
from src.video.source import Frame  # noqa: E402  pylint: disable=wrong-import-position

RESOLUTIONS = [(640, 360), (1280, 720), (1920, 1080)]


def main() -> None:
    """Print median and p95 milliseconds per frame."""
    parser = argparse.ArgumentParser(description="Benchmark redaction cost per frame")
    parser.add_argument("--frames", type=int, default=60)
    args = parser.parse_args()
    redactor = build_redactor()
    rng = np.random.default_rng(0)
    for width, height in RESOLUTIONS:
        image = rng.integers(0, 255, (height, width, 3), dtype=np.uint8)
        redactor.apply(Frame(0, 0.0, image))  #Warm-up
        times = []
        for number in range(args.frames):
            start = time.perf_counter()
            redactor.apply(Frame(number, number / 5.0, image))
            times.append((time.perf_counter() - start) * 1000.0)
        times.sort()
        p95 = times[int(len(times) * 0.95) - 1]
        print(f"{width}x{height}: median {statistics.median(times):.1f} ms, p95 {p95:.1f} ms")  # CLI output


if __name__ == "__main__":
    main()
