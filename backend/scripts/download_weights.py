"""
#############################################################################
### Model weights downloader
###
### @file download_weights.py
### @author Sebastian Russo
### @date 2026
#############################################################################

Downloads the YuNet face detector (OpenCV model zoo, MIT) and verifies its
SHA-256. Run at image build time so the demo works offline:

    python scripts/download_weights.py --dest /models

Detector weights (RF-DETR) are added in Phase 3.
"""

#Native imports
import argparse
import hashlib
import sys
import urllib.request
from pathlib import Path

YUNET_URL = (
    "https://github.com/opencv/opencv_zoo/raw/main/models/face_detection_yunet/"
    "face_detection_yunet_2023mar.onnx"
)
YUNET_SHA256 = "8f2383e4dd3cfbb4553ea8718107fc0423210dc964f9f4280604804ed2552fa4"
YUNET_FILENAME = "yunet.onnx"


def sha256_of(path: Path) -> str:
    """SHA-256 hex digest of a file."""
    digest = hashlib.sha256()
    with open(path, "rb") as handle:
        for chunk in iter(lambda: handle.read(1024 * 1024), b""):
            digest.update(chunk)
    return digest.hexdigest()


def download(url: str, dest: Path, expected_sha256: str) -> None:
    """Download ``url`` to ``dest`` and verify the hash. Existing valid files are kept."""
    if dest.is_file() and sha256_of(dest) == expected_sha256:
        print(f"{dest} already present and verified")
        return
    dest.parent.mkdir(parents=True, exist_ok=True)
    tmp = dest.with_suffix(".part")
    with urllib.request.urlopen(url, timeout=60) as response, open(tmp, "wb") as out:  # nosec B310
        out.write(response.read())
    actual = sha256_of(tmp)
    if actual != expected_sha256:
        tmp.unlink(missing_ok=True)
        raise SystemExit(f"SHA-256 mismatch for {url}: expected {expected_sha256}, got {actual}")
    tmp.replace(dest)
    print(f"downloaded {dest} ({actual})")


DETECTOR_FILENAME = "rf-detr-nano.pth"
DETECTOR_SHA256 = "d8d6b9ee57d4d0ed2b1f305163624712a0532cb7bce0c747317984fc5457440d"


def download_detector(dest: Path) -> None:
    """Fetch the RF-DETR Nano checkpoint through the rfdetr package, copy it to ``dest`` and verify it."""
    target = dest / DETECTOR_FILENAME
    if target.is_file() and sha256_of(target) == DETECTOR_SHA256:
        print(f"{target} already present and verified")
        return
    import shutil  # pylint: disable=import-outside-toplevel
    from rfdetr import RFDETRNano  # pylint: disable=import-outside-toplevel
    RFDETRNano()  #Downloads the checkpoint into ~/.roboflow/models on first use
    cached = Path.home() / ".roboflow" / "models" / DETECTOR_FILENAME
    if not cached.is_file():
        raise SystemExit(f"checkpoint not found after download: {cached}")
    actual = sha256_of(cached)
    if actual != DETECTOR_SHA256:
        raise SystemExit(f"SHA-256 mismatch for {DETECTOR_FILENAME}: expected {DETECTOR_SHA256}, got {actual}")
    dest.mkdir(parents=True, exist_ok=True)
    shutil.copyfile(cached, target)
    print(f"stored {target} ({actual})")


def main() -> None:
    """CLI entry point."""
    parser = argparse.ArgumentParser(description="Download MMSS model weights")
    parser.add_argument("--dest", default="models", help="target directory")
    parser.add_argument("--detector", action="store_true", help="also fetch the RF-DETR checkpoint")
    args = parser.parse_args()
    if args.detector:
        download_detector(Path(args.dest))
    else:
        download(YUNET_URL, Path(args.dest) / YUNET_FILENAME, YUNET_SHA256)


if __name__ == "__main__":
    sys.exit(main())
