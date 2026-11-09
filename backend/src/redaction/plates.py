"""
#############################################################################
### Plate regions for redaction
###
### @file plates.py
### @author Sebastian Russo
### @date 2026
#############################################################################

Without a plate model, the lower band of every vehicle box is pixelated. Vehicle
boxes come from an injected `VehicleLocator` so tests can script them. The real
binding to the general detector arrives with the detector bank (B3.6).
"""

#Native imports
from typing import Protocol

#Third-party imports
import numpy as np

from src.redaction.types import PixelBox

BAND_START = 0.55  #Fraction of the vehicle box height where the lower band starts


class VehicleLocator(Protocol):
    """Returns vehicle boxes for an image (source pixels)."""

    def locate(self, image: np.ndarray) -> list[PixelBox]:
        """Return vehicle boxes."""


class NullVehicleLocator:
    """Placeholder until the general detector is bound (B3.6): reports no vehicles."""

    def locate(self, image: np.ndarray) -> list[PixelBox]:
        return []


def lower_bands(vehicle_boxes: list[PixelBox]) -> list[PixelBox]:
    """The lower part of each vehicle box, across its full width."""
    bands = []
    for box in vehicle_boxes:
        top = box.y1 + (box.y2 - box.y1) * BAND_START
        bands.append(PixelBox(box.x1, top, box.x2, box.y2))
    return bands
