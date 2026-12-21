# IoU, NMS and mAP@0.5

Three ideas carry most of object-detection evaluation. Each one is a few lines of NumPy in this project.

## Intersection over union (IoU)

IoU measures how well two boxes agree: the area they share divided by the area they cover together.

Worked example. Box A is `(0, 0, 10, 10)`, box B is `(5, 0, 15, 10)`.

- Overlap: x from 5 to 10, y from 0 to 10, so 5 × 10 = **50**.
- Union: 100 + 100 − 50 = **150**.
- IoU = 50 / 150 = **0.33**.

A detection matches a labelled product at IoU ≥ 0.5. Shift a 12 × 10 box sideways by 4 pixels and the overlap
is 80 pixels² while the union is 160 pixels². The IoU is exactly 0.5, so the boxes match. A larger shift fails.

Code: [`iou_matrix` in backend/vision/boxes.py](../../backend/vision/boxes.py) computes every pair at once.

## Non-maximum suppression (NMS)

A detector proposes many overlapping boxes for one product. NMS keeps the best and drops its near-copies:

1. Sort boxes by score.
2. Keep the top box; drop every remaining box whose IoU with it is above a threshold (0.5 here).
3. Repeat with what is left.

On a shelf, neighbouring products touch but rarely overlap by more than half, so 0.5 keeps neighbours apart. A
lower threshold (0.3) would start deleting real neighbours on tightly packed shelves; a higher one (0.7) leaves
duplicate boxes on one product, and duplicates count as false positives.

Code: [`nms` in backend/vision/boxes.py](../../backend/vision/boxes.py).

## Average precision at IoU 0.5 (AP@0.5, "mAP@0.5" when averaged over classes)

Sort all detections by score. Walk down the list and mark each one as a true positive (it matches an unmatched
labelled box with IoU ≥ 0.5) or a false positive. After each step you have a precision and a recall:

| Rank | Score | Match? | TP | FP | Precision | Recall (2 objects) |
| --- | --- | --- | --- | --- | --- | --- |
| 1 | 0.9 | yes | 1 | 0 | 1.00 | 0.5 |
| 2 | 0.8 | no | 1 | 1 | 0.50 | 0.5 |
| 3 | 0.7 | yes | 2 | 1 | 0.67 | 1.0 |

AP is the area under this precision-recall curve after making precision non-increasing from the right. The COCO
convention samples it at 101 recall points: precision is 1.0 up to recall 0.5 and 0.67 after, so
AP = (51 × 1.0 + 50 × 0.67) / 101 = **0.835**. The project's test for this exact case is in
[`tests/test_metrics.py`](../../tests/test_metrics.py). With one class (a product facing) AP and mAP are the same.

AP rewards a good *ranking*. It says nothing about the score you would pick for the app; that is why the
evaluation also reports precision, recall and false positives per image at one chosen threshold.

Code: [`match`, `average_precision` and `operating_point` in backend/evaluation/metrics.py](../../backend/evaluation/metrics.py).

## Try it

Exercises 1 and 2 in [`exercises/`](../../exercises/README.md) ask you to write IoU and AP yourself.
