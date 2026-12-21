"""Product and empty-shelf detection on a whole photo: tiles -> OWLv2 -> merge -> filters -> NMS.

`collect` runs the model and keeps every candidate above a low floor, so evaluation can try thresholds without
running the model again. `select` turns candidates into final detections with a `DetectorSettings`.
"""

from __future__ import annotations

from dataclasses import dataclass, field
from typing import Literal, Protocol

import numpy as np
from numpy.typing import NDArray

from backend.vision.boxes import Boxes, Scores, area, clip, nms
from backend.vision.geometry import Image
from backend.vision.owlv2 import RawOutput, sigmoid
from backend.vision.tiling import inside_tile, plan_tiles, to_source

FLOOR = 0.02
Scoring = Literal["prompt", "objectness", "mean"]


class Detector(Protocol):
    groups: dict[str, list[int]]

    def run(self, image: Image) -> RawOutput: ...


@dataclass(frozen=True)
class Candidates:
    """Every patch prediction above FLOOR, in source pixels, with all prompt logits kept."""

    boxes: Boxes
    logits: NDArray[np.float64]
    objectness: NDArray[np.float64]
    width: int
    height: int
    passes: int


@dataclass(frozen=True)
class DetectorSettings:
    tiles_per_side: int = 1
    scoring: Scoring = "prompt"
    threshold: float = 0.15
    nms_iou: float = 0.5
    max_area_fraction: float = 0.2
    container_suppression: bool = True
    empty_threshold: float = 0.2
    groups: dict[str, list[int]] = field(default_factory=dict)


@dataclass(frozen=True)
class Detections:
    products: Boxes
    product_scores: Scores
    empty: Boxes
    empty_scores: Scores


def collect(image: Image, detector: Detector, tiles_per_side: int) -> Candidates:
    height, width = image.shape[:2]
    tiles = plan_tiles(width, height, tiles_per_side)
    margin = 0.01 * max(width, height)
    boxes, logits, objectness = [], [], []
    for tile in tiles:
        raw = detector.run(image[tile.y:tile.y + tile.height, tile.x:tile.x + tile.width])
        mapped = to_source(raw.boxes, tile)
        best = sigmoid(raw.logits.max(axis=1))
        keep = inside_tile(mapped, tile, width=width, height=height, margin=margin) & (best >= FLOOR)
        boxes.append(mapped[keep])
        logits.append(raw.logits[keep])
        objectness.append(raw.objectness[keep])
    return Candidates(clip(np.concatenate(boxes), width, height), np.concatenate(logits),
                      np.concatenate(objectness), width, height, len(tiles))


def product_score(candidates: Candidates, settings: DetectorSettings) -> Scores:
    prompt = sigmoid(candidates.logits[:, settings.groups["product"]].max(axis=1))
    if settings.scoring == "prompt":
        return prompt
    objectness = sigmoid(candidates.objectness)
    if settings.scoring == "objectness":
        return objectness
    result: Scores = np.sqrt(prompt * objectness)
    return result


def suppress_containers(boxes: Boxes, minimum_inside: int = 3) -> NDArray[np.bool_]:
    """False for boxes that contain the centres of several other detections (a shelf section, not a product)."""
    if len(boxes) < minimum_inside + 1:
        return np.ones(len(boxes), dtype=bool)
    centres = (boxes[:, :2] + boxes[:, 2:]) / 2
    inside = ((centres[None, :, 0] > boxes[:, None, 0]) & (centres[None, :, 0] < boxes[:, None, 2])
              & (centres[None, :, 1] > boxes[:, None, 1]) & (centres[None, :, 1] < boxes[:, None, 3]))
    np.fill_diagonal(inside, False)
    keep: NDArray[np.bool_] = inside.sum(axis=1) < minimum_inside
    return keep


def select(candidates: Candidates, settings: DetectorSettings, threshold: float | None = None) -> Detections:
    limit = settings.threshold if threshold is None else threshold
    image_area = candidates.width * candidates.height
    sizes = area(candidates.boxes)
    sane = (sizes > 64) & (sizes < settings.max_area_fraction * image_area)
    scores = product_score(candidates, settings)
    chosen = np.flatnonzero(sane & (scores >= limit))
    order = chosen[nms(candidates.boxes[chosen], scores[chosen], settings.nms_iou)]
    products, product_scores = candidates.boxes[order], scores[order]
    if settings.container_suppression:
        keep = suppress_containers(products)
        products, product_scores = products[keep], product_scores[keep]
    empty_scores = sigmoid(candidates.logits[:, settings.groups["empty"]].max(axis=1))
    empty_pick = np.flatnonzero(sane & (empty_scores >= settings.empty_threshold))
    empty_order = empty_pick[nms(candidates.boxes[empty_pick], empty_scores[empty_pick], 0.3)]
    return Detections(products, product_scores, candidates.boxes[empty_order], empty_scores[empty_order])
