"""Exercise 5: gaps between products in one row.

`boxes` are the products of one shelf row, in any order. The row runs from `left` to `right` (the shelf's ends).
Return every empty horizontal interval (start, end) that is at least `k` x the median product width, from left to
right, including the stretches at either end. Overlapping boxes cover each other: no gap inside an overlap.
"""

Box = tuple[float, float, float, float]


def find_gaps(boxes: list[Box], left: float, right: float, k: float = 1.0) -> list[tuple[float, float]]:
    raise NotImplementedError("Write this: see exercises/test_gaps.py")
