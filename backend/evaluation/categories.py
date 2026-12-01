"""Which Commons photos supply category reference crops, which supply held-out test crops, and their labels.

Crops come from the product detector, so a few are not products (a price tag, part of a shelf edge). The category
of a crop comes from where it sits in the photo; the region rules below were drafted by the coding agent by looking
at each photo and still need a human check.
"""

from __future__ import annotations

from collections.abc import Callable
from dataclasses import dataclass

import numpy as np

from backend.vision.boxes import Boxes

Rule = Callable[[float, float], str | None]  # (centre x, centre y) in source pixels -> category or None (skip)


def everywhere(category: str) -> Rule:
    return lambda _x, _y: category


def tesco_reference(x: float, y: float) -> str | None:
    """Paper towels and toilet tissue on the second and third shelves (the end-cap at the left is skipped)."""
    return "household" if x >= 290 and 380 < y < 950 else None


def tesco_test(x: float, y: float) -> str | None:
    """Chocolate Easter eggs on the top shelf and nappies on the lowest shelves: held out from the gallery."""
    if x < 290:
        return None
    if y < 380:
        return "snacks"
    return "household" if y > 1200 else None


def pekela(x: float, y: float) -> str | None:
    return "household" if y > 600 and x < 1750 else None  # toilet-paper packs on the floor shelf


def bevorratung(x: float, _y: float) -> str | None:
    return "pantry" if x < 700 else None  # pasta bags on the left; the right side is empty baskets


@dataclass(frozen=True)
class Source:
    photo: str
    rule: Rule
    use: str  # "reference", "val" or "test"


SOURCES = [
    Source("energy-drinks.jpg", everywhere("drinks"), "reference"),
    Source("candy.jpg", everywhere("snacks"), "reference"),
    Source("spices.jpg", everywhere("pantry"), "reference"),
    Source("honey.jpg", everywhere("pantry"), "reference"),
    Source("tesco-easter-eggs.jpg", tesco_reference, "reference"),
    Source("pekela-toilet-paper.jpg", pekela, "reference"),
    Source("coke-shelves.jpg", everywhere("drinks"), "val"),
    Source("bevorratung.jpg", bevorratung, "val"),
    Source("tesco-easter-eggs.jpg", tesco_test, "test"),
    Source("consum-pasta.jpg", everywhere("pantry"), "test"),
]


def usable(boxes: Boxes, width: int, height: int) -> np.ndarray:
    """Boxes big enough to show a product and not so big that they are a shelf section."""
    w, h = boxes[:, 2] - boxes[:, 0], boxes[:, 3] - boxes[:, 1]
    aspect = np.maximum(w, h) / np.maximum(np.minimum(w, h), 1)
    return (w >= 24) & (h >= 24) & (w * h <= 0.08 * width * height) & (aspect <= 6)


def label(boxes: Boxes, rule: Rule) -> list[str | None]:
    return [rule(float((x1 + x2) / 2), float((y1 + y2) / 2)) for x1, y1, x2, y2 in boxes]
