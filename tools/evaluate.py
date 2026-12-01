"""Run held-out facing evaluation and CPU timing using the serving detectors."""
import hashlib
import json
import os
import platform
from time import perf_counter_ns

import cv2
import numpy as np

from backend.inspection.catalog import scene_manifest
from backend.settings import DATA
from backend.vision.facings import BASELINE, CLASSIFIER, inspect, weights
from backend.vision.geometry import map_points, rectify
from tools.metrics import polygon_iou
from tools.train import load_fixture


def digest(name):
    return hashlib.sha256((DATA / name).read_bytes()).hexdigest()


def audit_split(scenes):
    groups: dict[str, set[str]] = {}
    for scene in scenes:
        groups.setdefault(scene["scene"], set()).add(scene["split"])
    if any(len(parts) != 1 for parts in groups.values()):
        raise ValueError("A shelf group crossed the split")
    if set(weights()["train_scenes"]) != {group for group, parts in groups.items() if parts == {"train"}}:
        raise ValueError("Model does not match the recorded training split")


def summary(rows, label):
    tp = sum(row["truth"] == label and row["prediction"] == label for row in rows)
    fp = sum(row["truth"] != label and row["prediction"] == label for row in rows)
    fn = sum(row["truth"] == label and row["prediction"] != label for row in rows)
    return {"tp": tp, "fp": fp, "fn": fn,
            "precision": round(tp / (tp + fp), 4) if tp + fp else None,
            "recall": round(tp / (tp + fn), 4) if tp + fn else None}


def timing(values):
    return {f"p{p}_ms": round(float(np.percentile(values, p)), 3) for p in (50, 95)}


def measure(detector, scenes):
    rows, wall = [], []
    weights.cache_clear()
    first_scene, first_image = scenes[0]
    start = perf_counter_ns()
    inspect(first_image, first_scene["corners"], detector)
    first_ms = (perf_counter_ns() - start) / 1e6
    for scene, image in scenes:
        for _ in range(15):
            t0 = perf_counter_ns()
            _, report = inspect(image, scene["corners"], detector)
            wall.append((perf_counter_ns() - t0) / 1e6)
        for expected, finding in zip(scene["truth"], report["findings"], strict=True):
            overlap = polygon_iou(expected["source_polygon"], finding["source_polygon"],
                                  scene["width"], scene["height"])
            rows.append({"scene": scene["id"], "condition": scene["condition"], "facing": finding["id"],
                         "truth": expected["label"], "prediction": finding["prediction"],
                         "score": finding["score"], "uncertain": finding["uncertain"], "iou": overlap})
    return {"classes": {label: summary(rows, label) for label in ("gap", "occupied")},
            "first_call_wall_ms": round(first_ms, 3), "wall_latency": timing(wall),
            "images_per_second_serial": round(1000 / np.mean(wall), 1),
            "geometry_mean_iou": round(float(np.mean([row["iou"] for row in rows])), 6), "rows": rows}


def evaluate():
    cv2.setNumThreads(1)
    scenes = scene_manifest()["scenes"]
    audit_split(scenes)
    held_out = [(scene, load_fixture(scene)) for scene in scenes if scene["split"] == "test"]
    example = next(scene for scene in scenes if scene["id"] == "glare-before")
    _, matrix, inverse = rectify(load_fixture(example), example["corners"])
    points = [p for row in example["truth"] for p in row["source_polygon"]]
    maximum_error = float(np.max(np.linalg.norm(map_points(map_points(points, matrix), inverse) - points, axis=1)))
    detectors = {name: measure(name, held_out) for name in (BASELINE, CLASSIFIER)}
    return {"schema": 1, "manifest_sha256": digest("scenes-v1.json"), "weights_sha256": digest("appearance-v1.json"),
            "platform": platform.platform(), "cpu": os.environ.get("SHELF_CPU_LABEL", platform.processor()),
            "python": platform.python_version(), "opencv": cv2.__version__, "numpy": np.__version__,
            "held_out_scenes": len(held_out), "held_out_facings": len(held_out) * 3, "unusable_scenes": 0,
            "runs_per_scene": 15, "threads": 1, "fixture_round_trip_max_px": maximum_error, "detectors": detectors}


if __name__ == "__main__":
    report = evaluate()
    (DATA / "evaluation-v1.json").write_text(json.dumps(report, indent=2) + "\n", encoding="utf-8")
    for detector, result in report["detectors"].items():
        print(detector, result["classes"], result["wall_latency"])
        print([(r["scene"], r["facing"], r["truth"], r["prediction"])
               for r in result["rows"] if r["truth"] != r["prediction"]])
