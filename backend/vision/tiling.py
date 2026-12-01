"""Bounded tiling for large shelf photos, with coordinate mapping back to the source image.

The detector always sees a 960 x 960 input. A whole 4,000 px photo shrinks about four times, so small products
become a few pixels wide. Splitting the photo into overlapping square tiles keeps more detail per product at the
cost of one detector pass per tile. Boxes found in a tile are shifted by the tile's offset; boxes that touch an
inner tile edge are dropped because the neighbouring tile sees the whole product.
"""

from __future__ import annotations

import math
from dataclasses import dataclass

import numpy as np
from numpy.typing import NDArray

from backend.vision.boxes import Boxes

MAX_TILES = 9


@dataclass(frozen=True)
class Tile:
    x: int
    y: int
    width: int
    height: int


def _positions(length: int, side: int, overlap: float) -> list[int]:
    if length <= side:
        return [0]
    count = math.ceil((length - side) / (side * (1 - overlap))) + 1
    step = (length - side) / (count - 1)
    return [round(index * step) for index in range(count)]


def plan_tiles(width: int, height: int, per_side: int, overlap: float = 0.2) -> list[Tile]:
    """Square tiles of one size covering the image; `per_side` tiles span the longer side."""
    if width <= 0 or height <= 0 or not 1 <= per_side <= 3 or not 0 <= overlap < 0.5:
        raise ValueError("invalid tiling request")
    if per_side == 1:
        return [Tile(0, 0, width, height)]
    longer = max(width, height)
    side = math.ceil(longer / (per_side - (per_side - 1) * overlap))
    tiles = [Tile(x, y, min(side, width - x), min(side, height - y))
             for y in _positions(height, side, overlap) for x in _positions(width, side, overlap)]
    if len(tiles) > MAX_TILES:
        raise ValueError("too many tiles")
    return tiles


def to_source(boxes: Boxes, tile: Tile) -> Boxes:
    """Shift tile-pixel boxes into source-image pixels."""
    return boxes + np.array([tile.x, tile.y, tile.x, tile.y], dtype=np.float64)


def inside_tile(boxes: Boxes, tile: Tile, *, width: int, height: int, margin: float) -> NDArray[np.bool_]:
    """True for source-pixel boxes that stay clear of the tile's inner edges (edges shared with another tile)."""
    left_inner, top_inner = tile.x > 0, tile.y > 0
    right_inner, bottom_inner = tile.x + tile.width < width, tile.y + tile.height < height
    keep = np.ones(len(boxes), dtype=bool)
    if left_inner:
        keep &= boxes[:, 0] > tile.x + margin
    if top_inner:
        keep &= boxes[:, 1] > tile.y + margin
    if right_inner:
        keep &= boxes[:, 2] < tile.x + tile.width - margin
    if bottom_inner:
        keep &= boxes[:, 3] < tile.y + tile.height - margin
    return keep
