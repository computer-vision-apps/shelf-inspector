"""Exercise 1: intersection over union.

Boxes are (x1, y1, x2, y2) in pixels with x2 > x1 and y2 > y1.
IoU = area of the overlap / area of the union. Two boxes that do not touch have IoU 0; identical boxes have 1.
"""


def iou(first: tuple[float, float, float, float], second: tuple[float, float, float, float]) -> float:
    raise NotImplementedError("Write this: see exercises/test_iou.py")
