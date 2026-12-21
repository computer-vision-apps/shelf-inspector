"""Render original, local synthetic shelf images and independent semantic truth."""
import hashlib
import json

import cv2
import numpy as np

from backend.inspection.catalog import PLANOGRAM
from backend.settings import DATA
from backend.vision.geometry import CORNERS, SIZE, box_points, map_points, projection

CANVAS = (860, 490)
STANDARD = [(84, 74), (764, 38), (807, 396), (56, 440)]
STEEP = [(91, 58), (728, 104), (788, 446), (56, 360)]
# A scene (including both timestamps) is assigned to exactly one split.
SCENES = [
    ("glare", "validation", "glare-before", "OEO", "glare"),
    ("glare", "validation", "glare-after", "OOO", "clean"),
    ("train-a", "train", "train-a", "EOO", "clean"),
    ("train-b", "train", "train-b", "OOE", "plain"),
    ("train-c", "train", "train-c", "OEE", "glare"),
    ("train-d", "train", "train-d", "EOE", "shadow"),
    ("train-e", "train", "train-e", "OEO", "tilt"),
    ("train-f", "train", "train-f", "EOO", "labels-missing"),
    ("val-b", "validation", "val-b", "EOO", "plain"),
    ("test-a", "test", "test-clean", "EOO", "clean"),
    ("test-b", "test", "test-glare", "OEO", "glare"),
    ("test-c", "test", "test-plain", "OOE", "plain"),
    ("test-d", "test", "test-tilt", "EOO", "tilt"),
    ("test-e", "test", "test-occluded", "OEE", "occluded"),
    ("test-f", "test", "test-shadow", "OOE", "shadow"),
    ("test-g", "test", "test-missing-labels", "EEO", "labels-missing"),
    ("test-h", "test", "test-empty", "EEE", "clean"),
    ("test-i", "test", "test-low-detail", "OOE", "low-detail")
]
COLORS = [(108, 74, 36), (66, 100, 159), (63, 109, 85), (114, 55, 102)]


def paint_package(image, box, color, variant, *, condition, name=None):
    x, y, right, bottom = box
    left = x + 10 + variant % 8
    top = y + 38 + variant % 26
    base = bottom - 9
    cv2.rectangle(image, (left + 4, top + 5), (right - 4, base + 4), (92, 88, 82), -1)
    cv2.rectangle(image, (left, top), (right - 11, base), color, -1)
    cv2.rectangle(image, (left + 4, top + 4), (right - 15, top + 17), (215, 226, 226), -1)
    if condition in {"plain", "low-detail"}:
        cv2.rectangle(image, (left, top), (right - 11, base), color, -1)
    else:
        cv2.rectangle(image, (left + 9, top + 52), (right - 20, top + 107), (218, 228, 231), -1)
        cv2.putText(image, name or ["OAT", "TEA", "RICE"][variant % 3], (left + 16, top + 84),
                    cv2.FONT_HERSHEY_DUPLEX, 0.63, color, 1, cv2.LINE_AA)
        for offset in (125, 134, 143):
            cv2.line(image, (left + 15, top + offset), (right - 26, top + offset), (192, 198, 198), 2)
    for index in range(0, 19, 3):
        cv2.line(image, (right - 35 + index, base - 22), (right - 35 + index, base - 9), (45, 48, 45), 1)


def render_shelf(labels, seed, condition, product_names=None):
    width, height = SIZE
    rng = np.random.default_rng(seed)
    texture = rng.normal(0, 1.6, (height, width, 1))
    background = np.linspace(179, 151, height).reshape(height, 1, 1)
    if condition == "shadow":
        background -= 69
    image = np.clip(background + np.array([5, 11, 17]) + texture, 0, 255).astype(np.uint8)
    cv2.rectangle(image, (0, 0), (719, 39), (75, 55, 41), -1)
    cv2.rectangle(image, (0, 303), (719, 359), (73, 53, 38), -1)
    cv2.putText(image, "MARKET / SHELF A", (31, 25), cv2.FONT_HERSHEY_DUPLEX, .59, (228, 231, 227), 1, cv2.LINE_AA)
    for i, (facing, label) in enumerate(zip(PLANOGRAM["facings"], labels, strict=True)):
        box = facing["box"]
        x, y, right, bottom = box
        cv2.line(image, (x - 11, 43), (x - 11, 302), (127, 133, 138), 2)
        if label == "O":
            variant = seed if condition == "similar" else seed + i
            color = COLORS[variant % len(COLORS)]
            if condition in {"plain", "low-detail"}:
                color = (147, 153, 158) if condition == "low-detail" else (114, 117, 131)
            name = product_names[i] if product_names else None
            paint_package(image, box, color, variant, condition=condition, name=name)
        if condition != "labels-missing":
            cv2.rectangle(image, (x + 38, 319), (right - 38, 342), (224, 233, 237), -1)
            cv2.putText(image, facing["id"], (x + 80, 336), cv2.FONT_HERSHEY_DUPLEX,
                        .55, (55, 57, 60), 1, cv2.LINE_AA)
    if condition == "glare":
        index = labels.index("O")
        x, y, right, bottom = PLANOGRAM["facings"][index]["box"]
        cv2.ellipse(image, ((x + right) // 2, (y + bottom) // 2), (127, 116),
                    7, 0, 360, (250, 252, 255), -1, cv2.LINE_AA)
    if condition == "occluded":
        cv2.rectangle(image, (256, 100), (405, 295), (50, 67, 112), -1)
    if condition == "low-detail":
        image = cv2.GaussianBlur(image, (41, 41), 10)
    return image


def generate():
    (DATA / "fixtures").mkdir(exist_ok=True)
    entries = []
    for seed, (group, split, name, labels, condition) in enumerate(SCENES, start=31):
        # The before and after share the same shelf design.
        scene_seed = 31 if name == "glare-after" else seed
        corners = STEEP if condition == "tilt" else STANDARD
        transform = projection(CORNERS, corners)
        image = cv2.warpPerspective(render_shelf(labels, scene_seed, condition), transform, CANVAS,
                                    borderValue=(37, 33, 30))
        _, encoded = cv2.imencode(".png", image, [cv2.IMWRITE_PNG_COMPRESSION, 9])
        path = f"fixtures/{name}.png"
        (DATA / path).write_bytes(encoded.tobytes())
        truth = [
            {"id": facing["id"], "label": "occupied" if label == "O" else "gap",
             "source_polygon": map_points(box_points(facing["box"]), transform).round(6).tolist()}
            for facing, label in zip(PLANOGRAM["facings"], labels, strict=True)
        ]
        entries.append({"id": name, "scene": group, "split": split, "condition": condition,
                        "path": path, "sha256": hashlib.sha256(encoded).hexdigest(),
                        "width": CANVAS[0], "height": CANVAS[1], "corners": corners, "truth": truth})
    manifest = {"version": 1, "provenance": "Original procedural artwork. No external images or model weights.",
                "planogram": PLANOGRAM["id"], "scenes": entries}
    (DATA / "scenes-v1.json").write_text(json.dumps(manifest, indent=2) + "\n", encoding="utf-8")


if __name__ == "__main__":
    generate()
