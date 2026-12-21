"""Gap candidates: wide empty spaces between products in a row, plus bare shelf the detector calls empty.

Within each row the product boxes are sorted left to right. A space wider than `k` times the row's median product
width becomes a candidate. Its score grows with that ratio (0.5 at exactly `k`, 1.0 at `2k`). The pixels inside
the space are then checked for reasons to doubt it: clipped highlights (glare), busy texture (something is there
that the detector did not box, such as an occluding object or an unrecognised product) and weak neighbours
(the products on either side were themselves low-confidence detections).
"""

from __future__ import annotations

from dataclasses import dataclass, field
from typing import Literal

import cv2
import numpy as np

from backend.vision.boxes import Boxes, Scores, area, iou_matrix, nms
from backend.vision.geometry import Image
from backend.vision.rows import Row

Reason = Literal["wide-space", "empty-detected", "low-confidence", "glare", "occluded"]
UNCERTAIN_REASONS = {"low-confidence", "glare", "occluded"}
PRIORITY: tuple[Reason, ...] = ("glare", "occluded", "low-confidence", "empty-detected")
Box = tuple[float, float, float, float]


@dataclass(frozen=True)
class GapSettings:
    k: float = 1.0
    glare_fraction: float = 0.12
    texture_edges: float = 0.10
    weak_margin: float = 0.05
    empty_cover: float = 0.3
    # True: a row runs from the left to the right edge of the photo (or of the marked shelf region), so empty
    # stretches at either end count. False: a row only spans the range where products were detected.
    full_width: bool = True
    # Rows with fewer detected products than this are too thin to judge and produce no gaps.
    min_row_products: int = 1
    # How products are grouped into rows: by their bottom edge (resting on a shelf) or by their centre.
    row_anchor: Literal["bottom", "centre"] = "bottom"


@dataclass(frozen=True)
class ShelfScene:
    """Everything the gap search needs about one photo."""

    image: Image
    products: Boxes
    scores: Scores
    empty: Boxes
    empty_scores: Scores
    threshold: float
    settings: GapSettings = field(default_factory=GapSettings)


@dataclass(frozen=True)
class Gap:
    box: Box
    row: int
    width_ratio: float
    score: float
    reason: Reason
    evidence: list[Reason] = field(default_factory=list)

    @property
    def uncertain(self) -> bool:
        return self.reason in UNCERTAIN_REASONS or self.width_ratio < 1.25


def spaces(row: Row, boxes: Boxes, left: float, right: float) -> list[tuple[float, float]]:
    """Empty horizontal intervals in a row, including the ends up to the shelf extent."""
    intervals = sorted((float(boxes[i, 0]), float(boxes[i, 2])) for i in row.members)
    found, cursor = [], left
    for start, end in intervals:
        if start > cursor:
            found.append((cursor, start))
        cursor = max(cursor, end)
    if right > cursor:
        found.append((cursor, right))
    return found


def pixel_evidence(image: Image, box: Box, settings: GapSettings) -> list[Reason]:
    x1, y1, x2, y2 = (max(round(value), 0) for value in box)
    patch = image[y1:y2, x1:x2]
    if patch.size == 0:
        return []
    gray = cv2.cvtColor(patch, cv2.COLOR_BGR2GRAY)
    evidence: list[Reason] = []
    if float(np.mean(gray >= 244)) >= settings.glare_fraction:
        evidence.append("glare")
    if float(np.mean(cv2.Canny(gray, 60, 150) > 0)) >= settings.texture_edges:
        evidence.append("occluded")
    return evidence


def empty_support(scene: ShelfScene, box: Box) -> float:
    """Best empty-shelf score among detections that cover enough of the gap."""
    if not len(scene.empty):
        return 0.0
    empty = scene.empty
    width = np.clip(np.minimum(box[2], empty[:, 2]) - np.maximum(box[0], empty[:, 0]), 0, None)
    height = np.clip(np.minimum(box[3], empty[:, 3]) - np.maximum(box[1], empty[:, 1]), 0, None)
    cover = width * height / max(float(area(np.asarray([box]))[0]), 1.0)
    supported = cover >= scene.settings.empty_cover
    return float(scene.empty_scores[supported].max()) if supported.any() else 0.0


def neighbours_weak(scene: ShelfScene, row: Row, start: float, end: float) -> bool:
    boxes = scene.products
    left = [i for i in row.members if boxes[i, 2] <= start + 1]
    right = [i for i in row.members if boxes[i, 0] >= end - 1]
    near = ([left[-1]] if left else []) + ([right[0]] if right else [])
    limit = scene.threshold + scene.settings.weak_margin
    return bool(near) and all(scene.scores[i] < limit for i in near)


def primary(evidence: list[Reason]) -> Reason:
    return next((reason for reason in PRIORITY if reason in evidence), "wide-space")


def row_gaps(scene: ShelfScene, row: Row, extent: tuple[float, float]) -> list[Gap]:
    gaps = []
    for start, end in spaces(row, scene.products, *extent):
        ratio = (end - start) / max(row.median_width, 1.0)
        if ratio < scene.settings.k:
            continue
        box = (start, row.top, end, row.bottom)
        evidence = pixel_evidence(scene.image, box, scene.settings)
        support = empty_support(scene, box)
        if support:
            evidence.append("empty-detected")
        if neighbours_weak(scene, row, start, end):
            evidence.append("low-confidence")
        score = max(min(1.0, ratio / (2 * scene.settings.k)), support)
        gaps.append(Gap(box, row.index, round(ratio, 3), round(score, 4), primary(evidence), evidence))
    return gaps


def bare_shelf(scene: ShelfScene) -> list[Gap]:
    """Empty-shelf detections that no product overlaps: whole bare sections a row-based search cannot see."""
    if not len(scene.empty):
        return []
    boxes = scene.products
    overlap = iou_matrix(scene.empty, boxes).max(axis=1) if len(boxes) else np.zeros(len(scene.empty))
    typical = float(np.median(boxes[:, 2] - boxes[:, 0])) if len(boxes) else 0.0
    gaps = []
    for box, score, touching in zip(scene.empty, scene.empty_scores, overlap, strict=True):
        if touching >= 0.1:
            continue
        values = (float(box[0]), float(box[1]), float(box[2]), float(box[3]))
        ratio = (values[2] - values[0]) / typical if typical else 0.0
        evidence: list[Reason] = ["empty-detected", *pixel_evidence(scene.image, values, scene.settings)]
        gaps.append(Gap(values, -1, round(ratio, 3), round(float(score), 4), primary(evidence), evidence))
    return gaps


def find_gaps(scene: ShelfScene, rows: list[Row]) -> list[Gap]:
    """All gap candidates in the photo, most confident first, with overlapping candidates merged."""
    gaps = bare_shelf(scene)
    boxes = scene.products
    if len(boxes):
        if scene.settings.full_width:
            extent = (0.0, float(scene.image.shape[1]))
        else:
            extent = (float(np.percentile(boxes[:, 0], 2)), float(np.percentile(boxes[:, 2], 98)))
        gaps += [gap for row in rows if len(row.members) >= scene.settings.min_row_products
                 for gap in row_gaps(scene, row, extent)]
    if not gaps:
        return []
    stacked = np.asarray([gap.box for gap in gaps], dtype=np.float64)
    keep = nms(stacked, np.asarray([gap.score for gap in gaps]), 0.5)
    overlap = iou_matrix(stacked[keep], boxes).max(axis=1) if len(boxes) else np.zeros(len(keep))
    return [gaps[int(i)] for i, touching in zip(keep, overlap, strict=True) if touching < 0.5]
