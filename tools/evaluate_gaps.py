"""Gap evaluation on the labelled Commons photos (data/annotations/commons-gaps-v1.json).

    python -m tools.evaluate_gaps collect   # run the detector on the 8 photos for both profiles, cache candidates
    python -m tools.evaluate_gaps tune      # choose the gap width ratio k on the 2 validation photos
    python -m tools.evaluate_gaps report    # score the 6 test photos with the frozen k

The six-photo split was inspected during development. This command replays exploratory gap scores.
"""

from __future__ import annotations

import argparse
import json
from dataclasses import replace
from datetime import UTC, datetime
from pathlib import Path
from typing import Any, Literal

import cv2
import numpy as np

from backend.evaluation.gaps import GapCounts, brightness_grid, score_gaps, summary
from backend.inspection.shelf import load_profile
from backend.settings import DATA, ROOT
from backend.vision.gaps import GapSettings, ShelfScene, find_gaps
from backend.vision.owlv2 import Owlv2
from backend.vision.products import collect, select
from backend.vision.rows import cluster_rows
from tools.evaluate_products import load, save

LABELS = DATA / "annotations" / "commons-gaps-v1.json"
CACHE = ROOT / ".cache" / "candidates" / "commons"
SETTINGS = DATA / "detector-settings.json"
GAP_SETTINGS = DATA / "gap-settings.json"
MODELS = ROOT / "models"
PROFILES = ("accurate", "fast")
K_GRID = (0.8, 1.0, 1.5, 2.0)
WIDTH_GRID = (True, False)
ROW_GRID = (1, 3)
ANCHOR_GRID: tuple[Literal["bottom", "centre"], ...] = ("bottom", "centre")


def labelled(split: str) -> list[tuple[str, np.ndarray[Any, Any], np.ndarray[Any, Any]]]:
    coco = json.loads(LABELS.read_text(encoding="utf-8"))
    out = []
    for image in coco["images"]:
        if image["split"] != split:
            continue
        rows = [a for a in coco["annotations"] if a["image_id"] == image["id"]]
        to_box = [[x, y, x + w, y + h] for x, y, w, h in (a["bbox"] for a in rows)]
        gaps = np.asarray([b for b, a in zip(to_box, rows, strict=True) if a["category_id"] == 1], float)
        ignore = np.asarray([b for b, a in zip(to_box, rows, strict=True) if a["category_id"] == 2], float)
        out.append((image["file_name"], gaps.reshape(-1, 4), ignore.reshape(-1, 4)))
    return out


def image(name: str) -> np.ndarray[Any, Any]:
    return np.asarray(cv2.imread(str(DATA / "photos" / name), cv2.IMREAD_COLOR), dtype=np.uint8)


def groups() -> dict[str, list[int]]:
    data: dict[str, list[int]] = json.loads((MODELS / "owlv2-queries.json").read_text(encoding="utf-8"))["groups"]
    return data


def run_collect() -> None:
    detector = Owlv2(MODELS / "owlv2-image.onnx", MODELS / "owlv2-queries.json", threads=8)
    for profile in PROFILES:
        tiles = load_profile(SETTINGS, profile, groups()).tiles_per_side
        for split in ("val", "test"):
            for name, _, _ in labelled(split):
                target = CACHE / f"t{tiles}" / f"{Path(name).stem}.npz"
                if not target.exists():
                    save(target, collect(image(name), detector, tiles), 0.0)
                    print(f"{profile} {name}", flush=True)


def pipeline_gaps(name: str, profile: str, options: GapSettings) -> tuple[np.ndarray[Any, Any], np.ndarray[Any, Any]]:
    settings = load_profile(SETTINGS, profile, groups())
    candidates, _ = load(CACHE / f"t{settings.tiles_per_side}" / f"{Path(name).stem}.npz")
    detections = select(candidates, settings)
    scene = ShelfScene(image(name), detections.products, detections.product_scores, detections.empty,
                       detections.empty_scores, settings.threshold, options)
    gaps = find_gaps(scene, cluster_rows(detections.products, anchor=options.row_anchor))
    boxes = np.asarray([gap.box for gap in gaps], float).reshape(-1, 4)
    return boxes, np.asarray([gap.score for gap in gaps], float)


def evaluate(split: str, method: str, options: GapSettings | None = None) -> dict[str, float]:
    total = GapCounts(0, 0, 0, 0, 0)
    photos = labelled(split)
    for name, gaps, ignore in photos:
        if method == "brightness-grid":
            boxes, scores = brightness_grid(image(name))
        else:
            boxes, scores = pipeline_gaps(name, method, options or GapSettings())
        total = total + score_gaps(boxes, scores, gaps, ignore)
    return summary(total, len(photos))


def options_key(options: GapSettings) -> str:
    return (f"k={options.k} full_width={options.full_width} min_row_products={options.min_row_products} "
            f"row_anchor={options.row_anchor}")


def run_tune() -> None:
    grid = [replace(GapSettings(), k=k, full_width=full, min_row_products=minimum, row_anchor=anchor)
            for anchor in ANCHOR_GRID for k in K_GRID for full in WIDTH_GRID for minimum in ROW_GRID]
    table: dict[str, dict[str, Any]] = {}
    chosen: dict[str, dict[str, Any]] = {}
    for profile in PROFILES:
        rows = {options_key(options): (options, evaluate("val", profile, options)) for options in grid}
        table[profile] = {key: result for key, (_, result) in rows.items()}
        for key, (_, result) in rows.items():
            print(profile, key, result)
        best = max(rows.values(), key=lambda pair: pair[1]["f1"])[0]
        chosen[profile] = {"k": best.k, "full_width": best.full_width, "min_row_products": best.min_row_products,
                           "row_anchor": best.row_anchor}
    GAP_SETTINGS.write_text(json.dumps({"chosen_on": "2 Commons validation photos (9 labelled gaps)",
                                        "rule": "best centre-in-gap F1; ties keep the earlier grid entry",
                                        "date": datetime.now(UTC).date().isoformat(), "profiles": chosen,
                                        "tuning_table": table}, indent=1) + "\n", encoding="utf-8",
                            newline="\n")
    print("frozen:", chosen)


def frozen_options(profile: str) -> GapSettings:
    values = json.loads(GAP_SETTINGS.read_text(encoding="utf-8"))["profiles"][profile]
    return replace(GapSettings(), **values)


def run_report(output: Path | None = None) -> None:
    methods: dict[str, Any] = {"brightness-grid": evaluate("test", "brightness-grid")}
    for profile in PROFILES:
        options = frozen_options(profile)
        methods[f"zero-shot-{profile}"] = evaluate("test", profile, options) | {"settings": options_key(options)}
    methods["appearance-logistic"] = "not applicable: it scores the fixed three-facing layout only"
    archive = DATA / "results" / "gaps-commons-test.json"
    previous = json.loads(archive.read_text(encoding="utf-8")) if archive.is_file() else {}
    report = {"dataset": "8 Wikimedia Commons photos (6 exploratory, 2 tuning), commons-gaps-v1",
              "labels": "draft gap boxes; independent check pending", "test_photos": len(labelled("test")),
              "scope": "Exploratory. Inspection of nj-jars.jpg prompted the bottom-edge row grouping.",
              "matching": "centre-in-gap (main) and IoU >= 0.3 one-to-one; ignore regions dropped",
              "methods": methods, "date": datetime.now(UTC).date().isoformat(),
              "earlier_run": previous.get("earlier_run")}
    out = output or archive
    out.parent.mkdir(exist_ok=True)
    out.write_text(json.dumps(report, indent=1) + "\n", encoding="utf-8", newline="\n")
    print(json.dumps(report, indent=1))


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("command", choices=["collect", "tune", "report"])
    parser.add_argument("--output", type=Path, help="write report JSON here instead of replacing the saved report")
    args = parser.parse_args()
    if args.command == "report":
        run_report(args.output)
    else:
        {"collect": run_collect, "tune": run_tune}[args.command]()


if __name__ == "__main__":
    main()
