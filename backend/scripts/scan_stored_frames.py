"""
#############################################################################
### Stored-frame privacy scan
###
### @file scan_stored_frames.py
### @author Sebastian Russo
### @date 2026
#############################################################################

Second pass over every stored image (sampled frames and evidence frames): runs the face detector
on each JPEG and reports the images where it still finds a face-like region.

READ THE RESULT WITH CARE. This is a tripwire, not proof, for two reasons measured in Phase 8:
1. YuNet re-detects pixelated blocks as faces. On a crowd clip with 1118 blurred faces, 121 of 137
   stored frames still had a detection at score 0.5 and 11 at 0.7, and the stored files do not keep
   face coordinates (by design), so a detection on a blurred block cannot be told from a missed face here.
2. It uses the same detector family that did the blurring, so it cannot find what that family misses.
It still catches a failed or skipped blur: an image with NO blurred area at all shows up as a large number
of confident detections. The stronger check is the `slow` test
`test_every_face_visible_in_the_output_image_lies_inside_a_blurred_area`, which runs on the UNBLURRED
frame next to the production redactor. The recording still has to be checked by eye, frame by frame
(see the pre-demo checklist). The script only reads files and never prints image content.

Run from backend/:  python scripts/scan_stored_frames.py DIRECTORY [--threshold 0.3]
Exit code 1 when any image still shows a detectable face.
"""

#Native imports
import argparse
import sys
from pathlib import Path

BACKEND_DIR = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(BACKEND_DIR))

#Third-party imports
import cv2  # noqa: E402  pylint: disable=wrong-import-position

#Other files imports
from src.core_specs.configuration.settings import get_settings  # noqa: E402  pylint: disable=wrong-import-position
from src.redaction.faces import YuNetFaceDetector  # noqa: E402  pylint: disable=wrong-import-position


def main() -> int:
    """Scan, print one line per flagged file and a summary."""
    parser = argparse.ArgumentParser(description="Find stored images that still show a detectable face")
    parser.add_argument("directory", type=Path)
    parser.add_argument("--threshold", type=float, default=0.3, help="face score threshold (lower finds more)")
    parser.add_argument("--width", type=int, default=1280, help="detector input width (stored frames are at most 1280 wide)")
    args = parser.parse_args()
    detector = YuNetFaceDetector(get_settings().face_model_path, score_threshold=args.threshold,
                                 inference_width=args.width)
    scanned, flagged = 0, []
    for path in sorted(args.directory.rglob("*")):
        if path.suffix.lower() not in (".jpg", ".jpeg", ".png"):
            continue
        image = cv2.imread(str(path))
        if image is None:
            print(f"UNREADABLE {path}")  # CLI output
            flagged.append(path)
            continue
        scanned += 1
        faces = detector.detect(image)
        if faces:
            flagged.append(path)
            print(f"FACE {path} count={len(faces)}")  # CLI output
    print(f"scanned={scanned} flagged={len(flagged)} threshold={args.threshold}")  # CLI output
    return 1 if flagged else 0


if __name__ == "__main__":
    raise SystemExit(main())
