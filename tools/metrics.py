"""Reproducible polygon agreement on the canonical source pixel lattice."""
import cv2
import numpy as np


def polygon_iou(first, second, width, height):
    def rasterize(polygon):
        mask = np.zeros((height, width), dtype=np.uint8)
        # Subpixel inputs are rounded to 1/16 px, finer than the geometry tolerance.
        cv2.fillConvexPoly(mask, np.rint(np.asarray(polygon) * 16).astype(np.int32), 1, shift=4)
        return mask

    a, b = rasterize(first), rasterize(second)
    union = np.count_nonzero(a | b)
    return float(np.count_nonzero(a & b) / union) if union else 0.0
