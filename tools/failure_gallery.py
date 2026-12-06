"""Render the failure gallery: real Commons photos where the pipeline goes wrong, with labels and predictions.

    python -m tools.failure_gallery          # needs the cached candidates from `python -m tools.evaluate_gaps collect`

Each panel draws labelled gaps (red), ignore regions (blue outline), detected products (thin green) and predicted
gaps (yellow, with score). Images go to docs/evidence/failures/. The photos are CC0, CC BY or CC BY-SA (see
docs/dataset-register.md); the rendered panels keep the source photo's license.
"""

from __future__ import annotations

import json
from dataclasses import dataclass
from pathlib import Path
from typing import Any

import cv2
import numpy as np

from backend.inspection.shelf import load_profile
from backend.settings import DATA, ROOT
from backend.vision.products import select
from tools.evaluate_gaps import CACHE, SETTINGS, frozen_options, groups, image, labelled, pipeline_gaps
from tools.evaluate_products import load

OUT = ROOT / "docs" / "evidence" / "failures"
PROFILE = "fast"


@dataclass(frozen=True)
class Case:
    photo: str
    slug: str
    title: str
    crop: tuple[float, float, float, float] | None = None  # fraction of width/height to show: x1, y1, x2, y2


CASES = [
    Case("bevorratung.jpg", "tilt", "Tilt: the aisle recedes steeply, so few pasta bags are found, rows run "
         "together and the predicted gaps cut across the bare baskets instead of following each shelf"),
    Case("coke-shelves.jpg", "shelf-edge", "Shelf edges: price tags are boxed as products and form thin rows of "
         "their own, which adds narrow false gaps along the shelf edge (the bare stretch at the left is found)",
         (0, 0.08, 1, 0.4)),
    Case("tesco-easter-eggs.jpg", "occlusion", "Occlusion: a hanging display in front of the bay splits the bare "
         "shelves behind it, and its own packs are boxed as products", (0.1, 0.4, 0.8, 0.75)),
    Case("london-drugs-toilet-paper.jpg", "bare-bay", "Bare bay: with no products on the shelves, rows come only "
         "from price tags and the empty-shelf prompt, so the lowest bare shelf is missed"),
]


def boxes_for(photo: str) -> tuple[np.ndarray[Any, Any], np.ndarray[Any, Any]]:
    for split in ("val", "test"):
        for name, gaps, ignore in labelled(split):
            if name == photo:
                return gaps, ignore
    raise KeyError(photo)


def render(case: Case) -> Path:
    canvas = image(case.photo).copy()
    settings = load_profile(SETTINGS, PROFILE, groups())
    candidates, _ = load(CACHE / f"t{settings.tiles_per_side}" / f"{Path(case.photo).stem}.npz")
    detections = select(candidates, settings)
    thickness = max(2, canvas.shape[1] // 600)
    for box in detections.products.astype(int):
        cv2.rectangle(canvas, tuple(box[:2]), tuple(box[2:]), (60, 200, 60), max(1, thickness - 1))
    gaps, ignore = boxes_for(case.photo)
    for box in ignore.astype(int):
        cv2.rectangle(canvas, tuple(box[:2]), tuple(box[2:]), (255, 150, 40), thickness)
    for box in gaps.astype(int):
        cv2.rectangle(canvas, tuple(box[:2]), tuple(box[2:]), (40, 40, 230), thickness + 2)
    predicted, scores = pipeline_gaps(case.photo, PROFILE, frozen_options(PROFILE))
    for box, score in zip(predicted.astype(int), scores, strict=True):
        cv2.rectangle(canvas, tuple(box[:2]), tuple(box[2:]), (0, 220, 255), thickness + 1)
        cv2.putText(canvas, f"{score:.2f}", (box[0] + 6, box[1] + 28), cv2.FONT_HERSHEY_SIMPLEX, 0.9,
                    (0, 220, 255), 2)
    if case.crop:
        height, width = canvas.shape[:2]
        x1, y1, x2, y2 = case.crop
        canvas = canvas[int(y1 * height):int(y2 * height), int(x1 * width):int(x2 * width)]
    scale = 1200 / max(canvas.shape[:2])
    out = OUT / f"{case.slug}.jpg"
    cv2.imwrite(str(out), cv2.resize(canvas, None, fx=scale, fy=scale, interpolation=cv2.INTER_AREA),
                [cv2.IMWRITE_JPEG_QUALITY, 82])
    return out


def render_matching() -> Path:
    """Possibly-misplaced flags on the Tesco photo with the demo layout: red where the flag is wrong."""
    from backend.inspection.service import analyze, photo_frame
    from backend.inspection.shelf import ShelfModels

    models = ShelfModels(ROOT / "models", 8, PROFILE)
    report, _ = analyze([photo_frame("shelf-household")], "owlv2-zero-shot", "shelf-household", models=models,
                        planogram="household-bay-demo")
    canvas = image("tesco-easter-eggs.jpg").copy()
    for finding in report["frames"][0]["findings"]:
        if finding["kind"] != "misplaced":
            continue
        points = np.asarray(finding["source_polygon"], dtype=np.int32)
        right = finding["category"] == "drinks" and finding["matched_category"] == "household"
        cv2.polylines(canvas, [points], isClosed=True, color=(60, 200, 60) if right else (40, 40, 230), thickness=5)
        x, y = points[0]
        cv2.putText(canvas, finding["matched_category"], (int(x) + 4, int(y) + 26), cv2.FONT_HERSHEY_SIMPLEX, 0.8,
                    (255, 255, 255), 3)
    height = canvas.shape[0]
    canvas = canvas[:int(0.5 * height)]
    scale = 1200 / max(canvas.shape[:2])
    out = OUT / "similar-packaging.jpg"
    cv2.imwrite(str(out), cv2.resize(canvas, None, fx=scale, fy=scale, interpolation=cv2.INTER_AREA),
                [cv2.IMWRITE_JPEG_QUALITY, 82])
    return out


def main() -> None:
    OUT.mkdir(parents=True, exist_ok=True)
    photos = {p["file"]: p for p in json.loads((DATA / "photos" / "photos.json").read_text(encoding="utf-8"))["photos"]}
    index = []
    for case in CASES:
        path = render(case)
        photo = photos[case.photo]
        index.append({"file": path.name, "title": case.title, "photo": case.photo, "author": photo["author"],
                      "license": photo["license"], "source": photo["source_page"]})
        print(path.relative_to(ROOT))
    path = render_matching()
    photo = photos["tesco-easter-eggs.jpg"]
    index.append({"file": path.name, "title": "Similar packaging: with the demo layout, paper towels on the shelf "
                  "marked for drinks are rightly flagged (green), but a few colourful Easter-egg boxes on the top "
                  "shelf are flagged as drinks or household (red)", "photo": photo["file"],
                  "author": photo["author"], "license": photo["license"], "source": photo["source_page"]})
    print(path.relative_to(ROOT))
    (OUT / "index.json").write_text(json.dumps(index, indent=1, ensure_ascii=False) + "\n", encoding="utf-8",
                                    newline="\n")


if __name__ == "__main__":
    main()
