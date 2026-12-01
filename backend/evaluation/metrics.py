"""Detection metrics: greedy matching at an IoU threshold, average precision and operating-point counts.

Matching follows the PASCAL VOC / COCO convention: detections are visited from the highest score down; each one
takes the unmatched ground-truth box it overlaps most, if that overlap reaches the threshold. A ground-truth box
can be matched once, so a duplicate detection of the same product counts as a false positive.
"""

from __future__ import annotations

from dataclasses import dataclass

import numpy as np
from numpy.typing import NDArray

from backend.vision.boxes import Boxes, Scores, iou_matrix


@dataclass(frozen=True)
class ImageResult:
    """Per-detection outcome for one image, sorted by descending score."""

    scores: NDArray[np.float64]
    true_positive: NDArray[np.bool_]
    ground_truth: int


def match(detections: Boxes, scores: Scores, truth: Boxes, threshold: float = 0.5) -> ImageResult:
    order = np.argsort(-scores, kind="stable")
    overlaps = iou_matrix(detections[order], truth)
    taken = np.zeros(len(truth), dtype=bool)
    hits = np.zeros(len(order), dtype=bool)
    for rank in range(len(order)):
        if not len(truth):
            break
        candidates = np.where(taken, -1.0, overlaps[rank])
        best = int(np.argmax(candidates))
        if candidates[best] >= threshold:
            taken[best] = True
            hits[rank] = True
    return ImageResult(scores[order].astype(np.float64), hits, len(truth))


def average_precision(results: list[ImageResult]) -> float:
    """COCO-style AP: precision interpolated at 101 recall points, pooled over all images."""
    total = sum(result.ground_truth for result in results)
    if total == 0:
        return float("nan")
    scores = np.concatenate([result.scores for result in results]) if results else np.zeros(0)
    hits = np.concatenate([result.true_positive for result in results]) if results else np.zeros(0, bool)
    order = np.argsort(-scores, kind="stable")
    tp = np.cumsum(hits[order])
    fp = np.cumsum(~hits[order])
    recall = tp / total
    precision = tp / np.maximum(tp + fp, 1)
    # Make precision monotonically decreasing from right to left (the "envelope").
    envelope = np.maximum.accumulate(precision[::-1])[::-1] if len(precision) else precision
    points = np.linspace(0, 1, 101)
    sampled = []
    for point in points:
        index = int(np.searchsorted(recall, point, side="left"))
        sampled.append(envelope[index] if index < len(envelope) else 0.0)
    return float(np.mean(sampled))


@dataclass(frozen=True)
class OperatingPoint:
    threshold: float
    precision: float
    recall: float
    true_positives: int
    false_positives: int
    false_negatives: int
    false_positives_per_image: float


def operating_point(results: list[ImageResult], threshold: float) -> OperatingPoint:
    tp = sum(int(result.true_positive[result.scores >= threshold].sum()) for result in results)
    fp = sum(int((~result.true_positive[result.scores >= threshold]).sum()) for result in results)
    total = sum(result.ground_truth for result in results)
    return OperatingPoint(threshold, tp / max(tp + fp, 1), tp / max(total, 1), tp, fp, total - tp,
                          fp / max(len(results), 1))
