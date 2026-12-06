"""Scoring gap candidates against labelled gaps, and the classical brightness-grid baseline.

Two matching rules are reported:

* centre-in-gap (main rule): a predicted gap is correct when its centre lies inside a labelled gap. Several
  predictions may fall in one long labelled gap; each is correct, but the labelled gap counts once for recall.
  This forgives a long bare shelf being split into pieces and boxes whose height differs from the label.
* IoU >= 0.3, one-to-one: the stricter detection-style rule; a labelled gap can be matched only once.

Predictions whose centre falls in an ignore region are dropped before either rule is applied.
"""

from __future__ import annotations

from dataclasses import dataclass

import cv2
import numpy as np
from numpy.typing import NDArray

from backend.vision.boxes import Boxes, Scores, iou_matrix
from backend.vision.geometry import Image


@dataclass(frozen=True)
class GapCounts:
    predictions: int
    correct: int
    labelled: int
    found: int
    iou_matches: int

    def __add__(self, other: GapCounts) -> GapCounts:
        return GapCounts(self.predictions + other.predictions, self.correct + other.correct,
                         self.labelled + other.labelled, self.found + other.found,
                         self.iou_matches + other.iou_matches)


def centres(boxes: Boxes) -> NDArray[np.float64]:
    result: NDArray[np.float64] = (boxes[:, :2] + boxes[:, 2:]) / 2
    return result


def inside(points: NDArray[np.float64], boxes: Boxes) -> NDArray[np.bool_]:
    """result[i, j]: point i lies inside box j."""
    if len(points) == 0 or len(boxes) == 0:
        return np.zeros((len(points), len(boxes)), dtype=bool)
    x, y = points[:, None, 0], points[:, None, 1]
    hit: NDArray[np.bool_] = (x >= boxes[None, :, 0]) & (x <= boxes[None, :, 2]) & (y >= boxes[None, :, 1]) & (
        y <= boxes[None, :, 3])
    return hit


def score_gaps(predicted: Boxes, scores: Scores, labelled: Boxes, ignore: Boxes) -> GapCounts:
    keep = ~inside(centres(predicted), ignore).any(axis=1) if len(predicted) else np.zeros(0, bool)
    predicted, scores = predicted[keep], scores[keep]
    hits = inside(centres(predicted), labelled)
    correct = int(hits.any(axis=1).sum())
    found = int(hits.any(axis=0).sum())
    overlaps = iou_matrix(predicted[np.argsort(-scores, kind="stable")], labelled)
    taken = np.zeros(len(labelled), dtype=bool)
    matches = 0
    for row in overlaps:
        candidates = np.where(taken, -1.0, row)
        if len(candidates) and candidates.max() >= 0.3:
            taken[int(np.argmax(candidates))] = True
            matches += 1
    return GapCounts(len(predicted), correct, len(labelled), found, matches)


def summary(counts: GapCounts, images: int) -> dict[str, float]:
    precision = counts.correct / counts.predictions if counts.predictions else 0.0
    recall = counts.found / counts.labelled if counts.labelled else 0.0
    return {
        "precision": round(precision, 4), "recall": round(recall, 4),
        "f1": round(2 * precision * recall / (precision + recall), 4) if precision + recall else 0.0,
        "iou30_precision": round(counts.iou_matches / counts.predictions, 4) if counts.predictions else 0.0,
        "iou30_recall": round(counts.iou_matches / counts.labelled, 4) if counts.labelled else 0.0,
        "false_positives_per_image": round((counts.predictions - counts.correct) / max(images, 1), 2),
        "predictions": counts.predictions, "labelled_gaps": counts.labelled,
    }


def brightness_grid(image: Image, *, columns: int = 16, rows: int = 12, threshold: float = 0.73,
                    level: int = 143) -> tuple[Boxes, Scores]:
    """The fixture shelf's brightness rule applied to a grid: a cell is a gap when 73% of it is bright.

    Neighbouring gap cells merge into one candidate box scored by its mean bright fraction.
    """
    height, width = image.shape[:2]
    gray = cv2.cvtColor(image, cv2.COLOR_BGR2GRAY)
    xs = np.linspace(0, width, columns + 1).astype(int)
    ys = np.linspace(0, height, rows + 1).astype(int)
    fractions = np.array([[float(np.mean(gray[ys[r]:ys[r + 1], xs[c]:xs[c + 1]] >= level)) for c in range(columns)]
                          for r in range(rows)])
    mask = (fractions >= threshold).astype(np.uint8)
    count, labels = cv2.connectedComponents(mask, connectivity=4)
    boxes, scores = [], []
    for label in range(1, count):
        cells = np.argwhere(labels == label)
        top, left = cells.min(axis=0)
        bottom, right = cells.max(axis=0)
        boxes.append([xs[left], ys[top], xs[right + 1], ys[bottom + 1]])
        scores.append(float(fractions[labels == label].mean()))
    return np.asarray(boxes, dtype=np.float64).reshape(-1, 4), np.asarray(scores, dtype=np.float64)
