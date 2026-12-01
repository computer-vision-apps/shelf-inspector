# Exercises

Small functions to write yourself. Each file has a stub that raises `NotImplementedError` and tests that describe
what it must do. There are no solutions in this repository on purpose; the app's own code solves each problem in a
slightly different shape, so read it only after you have a working answer.

Run them (they are skipped in the normal test run and in CI):

```powershell
.\.venv\Scripts\python.exe -m pytest -m exercise exercises -v
.\.venv\Scripts\python.exe -m pytest -m exercise exercises/test_iou.py -v   # one at a time
```

| File | You write | Background |
| --- | --- | --- |
| [`iou.py`](iou.py) | Intersection over union of two boxes | [IoU, NMS and mAP](../docs/learning/iou-nms-map.md) |
| [`average_precision.py`](average_precision.py) | AP for one class from scored detections | [IoU, NMS and mAP](../docs/learning/iou-nms-map.md) |
| [`tiling.py`](tiling.py) | Mapping a box found in a tile back to the full photo | [Tiling](../docs/learning/tiling.md) |
| [`rows.py`](rows.py) | Grouping product boxes into shelf rows | [Why dense shelves are hard](../docs/learning/dense-scenes.md) |
| [`gaps.py`](gaps.py) | Finding wide spaces between sorted boxes | [Why dense shelves are hard](../docs/learning/dense-scenes.md) |
| [`cosine.py`](cosine.py) | Best-matching category by cosine similarity | [Embeddings](../docs/learning/embeddings.md) |
| [`debug-shelf-edge.md`](debug-shelf-edge.md) | Diagnose a real failure | [Failure gallery](../docs/evaluation.md#failure-gallery) |

Work in order: IoU is used by the AP exercise, and rows are used by the gap exercise.
