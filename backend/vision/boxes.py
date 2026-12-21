"""Axis-aligned box arithmetic shared by detection, tiling, gap finding and evaluation.

Boxes are float arrays of shape (N, 4) holding [x1, y1, x2, y2] in pixel coordinates, with x2 > x1 and y2 > y1.
"""

import numpy as np
from numpy.typing import NDArray

Boxes = NDArray[np.float64]
Scores = NDArray[np.float64]


def as_boxes(values: object) -> Boxes:
    boxes = np.asarray(values, dtype=np.float64).reshape(-1, 4)
    return boxes


def area(boxes: Boxes) -> NDArray[np.float64]:
    return np.clip(boxes[:, 2] - boxes[:, 0], 0, None) * np.clip(boxes[:, 3] - boxes[:, 1], 0, None)


def iou_matrix(first: Boxes, second: Boxes) -> NDArray[np.float64]:
    """Intersection over union for every pair: result[i, j] compares first[i] with second[j]."""
    if len(first) == 0 or len(second) == 0:
        return np.zeros((len(first), len(second)))
    left = np.maximum(first[:, None, 0], second[None, :, 0])
    top = np.maximum(first[:, None, 1], second[None, :, 1])
    right = np.minimum(first[:, None, 2], second[None, :, 2])
    bottom = np.minimum(first[:, None, 3], second[None, :, 3])
    inter = np.clip(right - left, 0, None) * np.clip(bottom - top, 0, None)
    union = area(first)[:, None] + area(second)[None, :] - inter
    result: NDArray[np.float64] = np.where(union > 0, inter / np.maximum(union, 1e-12), 0.0)
    return result


def nms(boxes: Boxes, scores: Scores, iou_threshold: float, limit: int = 2000) -> NDArray[np.int64]:
    """Greedy non-maximum suppression. Returns kept indices, highest score first."""
    order = np.argsort(-scores, kind="stable")
    keep: list[int] = []
    while order.size and len(keep) < limit:
        best = int(order[0])
        keep.append(best)
        if order.size == 1:
            break
        overlaps = iou_matrix(boxes[best:best + 1], boxes[order[1:]])[0]
        order = order[1:][overlaps <= iou_threshold]
    return np.asarray(keep, dtype=np.int64)


def clip(boxes: Boxes, width: float, height: float) -> Boxes:
    clipped = boxes.copy()
    clipped[:, [0, 2]] = np.clip(clipped[:, [0, 2]], 0, width)
    clipped[:, [1, 3]] = np.clip(clipped[:, [1, 3]], 0, height)
    return clipped
