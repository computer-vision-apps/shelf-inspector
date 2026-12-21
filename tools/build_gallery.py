"""Build the category reference gallery and the labelled crops used to evaluate category matching.

    python -m tools.build_gallery

Runs the product detector (frozen "fast" settings) on the Commons photos listed in backend/evaluation/categories.py,
keeps confident, sensibly sized boxes, embeds each crop with DINOv2 and writes:

* data/gallery/gallery-v1.npz         reference embeddings and their categories (used by the app);
* data/gallery/crops-v1.json          every crop: photo, box, score, category, use (reference / val / test);
* data/gallery/heldout-v1.npz         embeddings of the val and test crops (used by tools/evaluate_matching.py).

At most 40 crops per category go into the gallery (chosen with a fixed seed) so no category dominates.
"""

from __future__ import annotations

import json
import random
from collections import defaultdict
from typing import Any

import cv2
import numpy as np

from backend.evaluation.categories import SOURCES, label, usable
from backend.inspection.shelf import load_profile
from backend.settings import DATA, ROOT
from backend.vision.embedding import Embedder
from backend.vision.matching import Gallery
from backend.vision.owlv2 import Owlv2
from backend.vision.products import collect, select

GALLERY = DATA / "gallery"
MODELS = ROOT / "models"
PER_CATEGORY = 40
SEED = 20261201


def detect(detector: Owlv2, image: np.ndarray[Any, Any]) -> tuple[np.ndarray[Any, Any], np.ndarray[Any, Any]]:
    settings = load_profile(DATA / "detector-settings.json", "fast", detector.groups)
    detections = select(collect(image, detector, settings.tiles_per_side), settings)
    return detections.products, detections.product_scores


def main() -> None:
    detector = Owlv2(MODELS / "owlv2-image.onnx", MODELS / "owlv2-queries.json", threads=8)
    embedder = Embedder(MODELS / "dinov2-small.onnx", threads=8)
    records: list[dict[str, Any]] = []
    crops: list[np.ndarray[Any, Any]] = []
    for source in SOURCES:
        image = np.asarray(cv2.imread(str(DATA / "photos" / source.photo), cv2.IMREAD_COLOR), dtype=np.uint8)
        boxes, scores = detect(detector, image)
        keep = usable(boxes, image.shape[1], image.shape[0])
        for box, score, category in zip(boxes[keep], scores[keep], label(boxes[keep], source.rule), strict=True):
            if category is None:
                continue
            x1, y1, x2, y2 = (round(value) for value in box)
            crops.append(image[y1:y2, x1:x2])
            records.append({"photo": source.photo, "box": [x1, y1, x2, y2], "score": round(float(score), 4),
                            "category": category, "use": source.use})
        print(source.photo, sum(record["photo"] == source.photo for record in records), "crops", flush=True)
    embeddings = embedder.embed(crops)
    reference = defaultdict(list)
    for index, record in enumerate(records):
        if record["use"] == "reference":
            reference[record["category"]].append(index)
    rng = random.Random(SEED)  # noqa: S311 - reproducible sampling, not security
    chosen = sorted(i for indices in reference.values() for i in rng.sample(indices, min(PER_CATEGORY, len(indices))))
    for index in chosen:
        records[index]["in_gallery"] = True
    GALLERY.mkdir(parents=True, exist_ok=True)
    Gallery(embeddings[chosen], [records[i]["category"] for i in chosen]).save(GALLERY / "gallery-v1.npz")
    heldout = [i for i, record in enumerate(records) if record["use"] != "reference"]
    np.savez_compressed(GALLERY / "heldout-v1.npz", embeddings=embeddings[heldout],
                        labels=np.asarray([records[i]["category"] for i in heldout]),
                        splits=np.asarray([records[i]["use"] for i in heldout]))
    manifest = {"seed": SEED, "per_category": PER_CATEGORY, "embedding_model": "facebook/dinov2-small",
                "detector_settings": "fast", "crops": records}
    (GALLERY / "crops-v1.json").write_text(json.dumps(manifest, indent=1) + "\n", encoding="utf-8", newline="\n")
    counts: dict[str, dict[str, int]] = defaultdict(lambda: defaultdict(int))
    for record in records:
        counts[record["use"]][record["category"]] += 1
    print(json.dumps({use: dict(values) for use, values in counts.items()}, indent=1))
    print("gallery:", {category: len(indices[:PER_CATEGORY]) for category, indices in reference.items()})


if __name__ == "__main__":
    main()
