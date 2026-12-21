"""Exercise 2: average precision for one class.

1. Sort the detections by score, highest first.
2. Walk down the list. A detection is a true positive if it overlaps a not-yet-matched ground-truth box with
   IoU >= 0.5 (use your `iou` from exercise 1 and match each truth box at most once); otherwise it is a false positive.
3. After each detection, compute precision = TP / (TP + FP) and recall = TP / (number of truth boxes).
4. AP is the area under the precision-recall curve. Use the "all-point" rule: first make precision non-increasing
   from right to left (each value becomes the best precision at that recall or any higher recall), then sum
   precision x (increase in recall) over the steps.

Return 0.0 when there are no detections, and raise ValueError when there are no truth boxes.
"""

Box = tuple[float, float, float, float]


def average_precision(detections: list[tuple[Box, float]], truth: list[Box], threshold: float = 0.5) -> float:
    raise NotImplementedError("Write this: see exercises/test_average_precision.py")
