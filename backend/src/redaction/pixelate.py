"""
#############################################################################
### Pixelation
###
### @file pixelate.py
### @author Sebastian Russo
### @date 2026
#############################################################################

Pixelates rectangles of an image in place. Pixelation (not a light Gaussian blur)
cannot be undone by sharpening. Boxes are padded and clipped to the image.
"""

#Third-party imports
import cv2
import numpy as np

from src.redaction.types import PixelBox

MIN_CELL = 8
TARGET_CELLS = 8


def expand_box(box: PixelBox, padding: float, width: int, height: int) -> tuple[int, int, int, int]:
    """Grow a box by ``padding`` of its size on each side and clip it to the image."""
    pad_x = (box.x2 - box.x1) * padding
    pad_y = (box.y2 - box.y1) * padding
    x1 = max(0, int(np.floor(box.x1 - pad_x)))
    y1 = max(0, int(np.floor(box.y1 - pad_y)))
    x2 = max(0, min(width, int(np.ceil(box.x2 + pad_x))))  #Never negative: a negative end would wrap in a slice
    y2 = max(0, min(height, int(np.ceil(box.y2 + pad_y))))
    return x1, y1, x2, y2


def pixelate_region(img: np.ndarray, region: tuple[int, int, int, int]) -> None:
    """Pixelate ``region`` (x1, y1, x2, y2) of ``img`` in place."""
    x1, y1, x2, y2 = region
    if x2 <= x1 or y2 <= y1:
        return
    roi = img[y1:y2, x1:x2]
    height, width = roi.shape[:2]
    if height < 2 or width < 2:
        return
    cell = max(MIN_CELL, min(height, width) // TARGET_CELLS)
    small = cv2.resize(roi, (max(1, width // cell), max(1, height // cell)), interpolation=cv2.INTER_AREA)
    img[y1:y2, x1:x2] = cv2.resize(small, (width, height), interpolation=cv2.INTER_NEAREST)


def pixelate_boxes(img: np.ndarray, boxes: list[PixelBox], padding: float) -> None:
    """Pixelate every box (padded, clipped) in place."""
    height, width = img.shape[:2]
    for box in boxes:
        pixelate_region(img, expand_box(box, padding, width, height))
