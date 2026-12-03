"""Evaluate two calibrated rows of an unseen synthetic shelf without fitting."""
import hashlib
import json

import cv2
import numpy as np

from backend.inspection.catalog import PLANOGRAM, scene_manifest
from backend.settings import DATA
from backend.vision.facings import BASELINE, CLASSIFIER
from backend.vision.geometry import CORNERS, box_points, map_points, projection
from tools.evaluate import audit_split, measure
from tools.fixtures import render_shelf
from tools.train import load_fixture

CANVAS = (960, 840)
ROWS = (
    ("upper", "OEO", (63, 88, 773, 365), ["RICE", None, "RICE"]),
    ("lower", "EOO", (79, 398, 800, 697), [None, "RICE", "TEA"]),
)


def fixture():
    shelf = np.full((760, 850, 3), (49, 54, 62), dtype=np.uint8)
    camera = projection([(0, 0), (849, 0), (849, 759), (0, 759)],
                        [(86, 40), (854, 104), (882, 742), (53, 801)])
    scenes = []
    for row, labels, (left, top, right, bottom), products in ROWS:
        corners = [(left, top), (right, top), (right, bottom), (left, bottom)]
        transform = projection(CORNERS, corners)
        image = render_shelf(labels, seed=602, condition="similar", product_names=products)
        shelf[top:bottom + 1, left:right + 1] = cv2.resize(
            image, (right - left + 1, bottom - top + 1), interpolation=cv2.INTER_AREA
        )
        categories = {"RICE": "pantry", "TEA": "drinks", None: None}
        truth = [{"id": facing["id"], "label": "gap" if label == "E" else "occupied",
                  "observed_category": categories[product],
                  "source_polygon": map_points(box_points(facing["box"]), camera @ transform).round(6).tolist()}
                 for facing, label, product in zip(PLANOGRAM["facings"], labels, products, strict=True)]
        scenes.append({"id": row, "scene": "challenge-two-row", "split": "test", "condition": "similar-packages",
                       "width": CANVAS[0], "height": CANVAS[1],
                       # Store the same subpixel precision as the ground-truth polygons.
                       "corners": map_points(corners, camera).round(6).tolist(),
                       "path": "fixtures/challenge-two-row.png", "truth": truth})
    frame = cv2.warpPerspective(shelf, camera, CANVAS, borderValue=(24, 26, 31))
    ok, encoded = cv2.imencode(".png", frame, [cv2.IMWRITE_PNG_COMPRESSION, 9])
    if not ok:
        raise ValueError("Unable to encode the synthetic challenge")
    blob = encoded.tobytes()
    checksum = hashlib.sha256(blob).hexdigest()
    for scene in scenes:
        scene["sha256"] = checksum
    return blob, scenes


def evaluate_challenge(scenes):
    base_scenes = scene_manifest()["scenes"]
    if any(scene["scene"] == scenes[0]["scene"] for scene in base_scenes):
        raise ValueError("Challenge shelf overlaps the primary benchmark")
    audit_split(base_scenes + scenes)
    frames = [(row, load_fixture(row)) for row in scenes]
    return {detector: measure(detector, frames) for detector in (BASELINE, CLASSIFIER)}


def main():
    cv2.setNumThreads(1)
    blob, scenes = fixture()
    (DATA / scenes[0]["path"]).write_bytes(blob)
    manifest = {"version": 1, "planogram": PLANOGRAM["id"], "scenes": scenes}
    (DATA / "challenge-v1.json").write_text(json.dumps(manifest, indent=2) + "\n", encoding="utf-8")
    result = {"schema": 1, "scene": "challenge-two-row", "row_count": 2, "facing_count": 6,
              "sha256": scenes[0]["sha256"], "detectors": evaluate_challenge(scenes)}
    (DATA / "challenge-results-v1.json").write_text(json.dumps(result, indent=2) + "\n", encoding="utf-8")
    for detector, metrics in result["detectors"].items():
        print(detector, metrics["classes"], metrics["geometry_mean_iou"])


if __name__ == "__main__":
    main()
