"""Product-box evaluation on the frozen SKU-110K subsets.

    python -m tools.evaluate_products collect --split val --tiles 1   # run the detector, cache candidates
    python -m tools.evaluate_products tune                            # compare settings on val, write the choice
    python -m tools.evaluate_products collect --split test --tiles N  # N from the frozen settings
    python -m tools.evaluate_products report                          # score test with the frozen settings
    python -m tools.evaluate_products trained --model models/rtdetr-r18-sku110k.onnx   # your fine-tuned detector
    python -m tools.evaluate_products latency --threads 8   # time both profiles on 20 test photos (idle machine)

Candidates are cached in .cache/candidates/ (git-ignored, derived from SKU-110K images). Tuning only reads the
`val` subset; `report` refuses to run unless data/detector-settings.json exists.
"""

from __future__ import annotations

import argparse
import json
import os
import platform
import time
from dataclasses import asdict, replace
from datetime import UTC, datetime
from itertools import product
from pathlib import Path
from typing import Any

import cv2
import numpy as np

from backend.evaluation import sku110k
from backend.evaluation.metrics import ImageResult, average_precision, match, operating_point
from backend.inspection.shelf import load_profile
from backend.settings import DATA, ROOT
from backend.vision.owlv2 import Owlv2
from backend.vision.products import Candidates, DetectorSettings, Scoring, collect, select
from backend.vision.rtdetr import RtDetr

SCORINGS: tuple[Scoring, ...] = ("prompt", "objectness", "mean")

CANDIDATES = ROOT / ".cache" / "candidates" / "sku110k"
SETTINGS = DATA / "detector-settings.json"
RESULTS = DATA / "results"
MODELS = ROOT / "models"


def cache_path(split: str, tiles: int, name: str, detector: str = "owlv2") -> Path:
    prefix = "" if detector == "owlv2" else f"{detector}-"
    return CANDIDATES / f"{prefix}{split}-t{tiles}" / f"{Path(name).stem}.npz"


def save(path: Path, candidates: Candidates, seconds: float) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    np.savez_compressed(path, boxes=candidates.boxes.astype(np.float32), logits=candidates.logits.astype(np.float32),
                        objectness=candidates.objectness.astype(np.float32),
                        meta=np.array([candidates.width, candidates.height, candidates.passes, seconds]))


def load(path: Path) -> tuple[Candidates, float]:
    with np.load(path, allow_pickle=False) as data:
        width, height, passes, seconds = data["meta"]
        return Candidates(data["boxes"].astype(np.float64), data["logits"].astype(np.float64),
                          data["objectness"].astype(np.float64), int(width), int(height), int(passes)), float(seconds)


def run_collect(split: str, tiles: int, threads: int, trained: Path | None = None) -> None:
    detector: Owlv2 | RtDetr = (RtDetr(trained, threads) if trained else
                                Owlv2(MODELS / "owlv2-image.onnx", MODELS / "owlv2-queries.json", threads=threads))
    kind = "rtdetr" if trained else "owlv2"
    names = sku110k.frozen_subset(split)
    detector.run(np.zeros((960, 960, 3), np.uint8))  # first call allocates; not timed
    for index, name in enumerate(names):
        target = cache_path(split, tiles, name, kind)
        if target.exists():
            continue
        decoded = cv2.imread(str(sku110k.CACHE / "images" / name), cv2.IMREAD_COLOR)
        if decoded is None:
            raise SystemExit(f"cannot decode {name}")
        image = np.asarray(decoded, dtype=np.uint8)
        start = time.perf_counter()
        candidates = collect(image, detector, tiles)
        save(target, candidates, time.perf_counter() - start)
        print(f"{index + 1}/{len(names)} {name} {candidates.passes} passes {time.perf_counter() - start:.1f}s",
              flush=True)


def score(split: str, settings: DetectorSettings, detector: str = "owlv2") -> tuple[list[ImageResult], list[float]]:
    truth = sku110k.load_boxes(split)
    results, seconds = [], []
    for name in sku110k.frozen_subset(split):
        candidates, elapsed = load(cache_path(split, settings.tiles_per_side, name, detector))
        detections = select(candidates, settings, threshold=0.02)
        results.append(match(detections.products, detections.product_scores, truth[name]))
        seconds.append(elapsed)
    return results, seconds


def best_threshold(results: list[ImageResult]) -> dict[str, Any]:
    best = max((operating_point(results, t) for t in np.arange(0.05, 0.6, 0.01)),
               key=lambda p: 2 * p.precision * p.recall / max(p.precision + p.recall, 1e-9))
    return {key: round(value, 4) if isinstance(value, float) else value for key, value in asdict(best).items()}


def groups() -> dict[str, list[int]]:
    data: dict[str, list[int]] = json.loads((MODELS / "owlv2-queries.json").read_text(encoding="utf-8"))["groups"]
    return data


def run_tune() -> None:
    rows: list[dict[str, Any]] = []
    base = DetectorSettings(groups=groups())
    for tiles, scoring, container in product((1, 2), SCORINGS, (True, False)):
        if not cache_path("val", tiles, sku110k.frozen_subset("val")[-1]).exists():
            continue
        settings = replace(base, tiles_per_side=tiles, scoring=scoring, container_suppression=container)
        results, seconds = score("val", settings)
        point = best_threshold(results)
        rows.append({"tiles_per_side": tiles, "scoring": scoring, "container_suppression": container,
                     "ap50": round(average_precision(results), 4), "best_f1_point": point,
                     "seconds_p50": round(float(np.percentile(seconds, 50)), 2)})
        print(json.dumps(rows[-1]))
    profiles = {"accurate": max(rows, key=lambda row: row["ap50"]),
                "fast": max((row for row in rows if row["tiles_per_side"] == 1), key=lambda row: row["ap50"])}
    frozen = {"chosen_on": "SKU-110K val subset (40 images)", "date": datetime.now(UTC).date().isoformat(),
              "rule": "accurate: highest AP@0.5 on val; fast: highest AP@0.5 with one detector pass. "
                      "Threshold: best F1 on val.",
              "profiles": {name: {"tiles_per_side": row["tiles_per_side"], "scoring": row["scoring"],
                                  "container_suppression": row["container_suppression"],
                                  "threshold": row["best_f1_point"]["threshold"], "nms_iou": base.nms_iou,
                                  "max_area_fraction": base.max_area_fraction,
                                  "empty_threshold": base.empty_threshold}
                           for name, row in profiles.items()},
              "tuning_table": rows}
    SETTINGS.write_text(json.dumps(frozen, indent=1) + "\n", encoding="utf-8", newline="\n")
    print("frozen:", json.dumps(frozen["profiles"], indent=1))


def frozen_settings(profile: str) -> DetectorSettings:
    if not SETTINGS.exists():
        raise SystemExit("Run `tune` first: test is only scored with settings frozen on val.")
    return load_profile(SETTINGS, profile, groups())


def run_report(output: Path | None = None) -> None:
    truth = sku110k.load_boxes("test")
    names = sku110k.frozen_subset("test")
    manifest = json.loads((MODELS / "manifest.json").read_text(encoding="utf-8"))
    profiles = {}
    for profile in ("accurate", "fast"):
        settings = frozen_settings(profile)
        results, seconds = score("test", settings)
        point = operating_point(results, settings.threshold)
        profiles[profile] = {
            "settings": asdict(settings) | {"groups": None},
            "ap50": round(average_precision(results), 4),
            "operating_point": {k: round(v, 4) if isinstance(v, float) else v for k, v in asdict(point).items()},
            "latency_seconds": {"p50": round(float(np.percentile(seconds, 50)), 2),
                                "p95": round(float(np.percentile(seconds, 95)), 2)},
        }
    report = {
        "dataset": "SKU-110K test subset (frozen)", "subset_file": "data/datasets/sku110k-eval.json",
        "dataset_sha256": json.loads((DATA / "datasets" / "sku110k.json").read_text())["sha256"],
        "images": len(names), "boxes": int(sum(len(truth[name]) for name in names)),
        "detector": "OWLv2 base patch16 ensemble, zero-shot (pretrained, not fine-tuned)",
        "model_sha256": manifest["owlv2"]["sha256"], "profiles": profiles,
        "latency_note": "Wall time per photo for tiling, preprocessing, ONNX passes and candidate filtering, "
                        "excluding JPEG decoding; 8 onnxruntime threads.",
        "hardware": {"cpu": os.environ.get("SHELF_CPU_LABEL", platform.processor()), "threads": 8,
                     "os": platform.platform(), "python": platform.python_version()},
        "date": datetime.now(UTC).date().isoformat(),
    }
    RESULTS.mkdir(exist_ok=True)
    target = output or RESULTS / "products-sku110k-test.json"
    target.write_text(json.dumps(report, indent=1) + "\n", encoding="utf-8", newline="\n")
    print(json.dumps(report, indent=1))


def run_trained(model: Path, tiles: int, threads: int) -> None:
    """Score a fine-tuned RT-DETR: threshold chosen on val, then one run on test."""
    settings = DetectorSettings(tiles_per_side=tiles, scoring="prompt", groups={"product": [0], "empty": [1]})
    report: dict[str, Any] = {"model": str(model.name), "tiles_per_side": tiles}
    for split in ("val", "test"):
        run_collect(split, tiles, threads, model)
        results, seconds = score(split, settings, "rtdetr")
        if split == "val":
            report["threshold"] = best_threshold(results)["threshold"]
        point = operating_point(results, report["threshold"])
        report[split] = {"ap50": round(average_precision(results), 4),
                         "operating_point": {k: round(v, 4) if isinstance(v, float) else v
                                             for k, v in asdict(point).items()},
                         "seconds_p50": round(float(np.percentile(seconds, 50)), 2)}
    RESULTS.mkdir(exist_ok=True)
    (RESULTS / "products-rtdetr-sku110k.json").write_text(json.dumps(report, indent=1) + "\n", encoding="utf-8",
                                                          newline="\n")
    print(json.dumps(report, indent=1))


def run_latency(threads: int, count: int = 20) -> None:
    """Wall time per photo for the whole detection path, measured on an otherwise idle machine."""
    detector = Owlv2(MODELS / "owlv2-image.onnx", MODELS / "owlv2-queries.json", threads=threads)
    names = sku110k.frozen_subset("test")[:count]
    images = [np.asarray(cv2.imread(str(sku110k.CACHE / "images" / name), cv2.IMREAD_COLOR), dtype=np.uint8)
              for name in names]
    detector.run(images[0][:960, :960])  # first call allocates; not timed
    result: dict[str, Any] = {"threads": threads, "photos": count, "cpu": os.environ.get("SHELF_CPU_LABEL",
                                                                                      platform.processor()),
                              "date": datetime.now(UTC).date().isoformat()}
    for profile in ("fast", "accurate"):
        settings = frozen_settings(profile)
        seconds = []
        for image in images:
            start = time.perf_counter()
            select(collect(image, detector, settings.tiles_per_side), settings)
            seconds.append(time.perf_counter() - start)
        result[profile] = {"p50": round(float(np.percentile(seconds, 50)), 2),
                           "p95": round(float(np.percentile(seconds, 95)), 2),
                           "mean_megapixels": round(float(np.mean([i.shape[0] * i.shape[1] for i in images])) / 1e6, 1)}
        print(profile, result[profile], flush=True)
    path = RESULTS / "latency.json"
    existing = json.loads(path.read_text(encoding="utf-8")) if path.exists() else {}
    existing[f"threads_{threads}"] = result
    path.write_text(json.dumps(existing, indent=1) + "\n", encoding="utf-8", newline="\n")


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("command", choices=["collect", "tune", "report", "trained", "latency"])
    parser.add_argument("--model", type=Path, help="fine-tuned RT-DETR ONNX file (for `trained`)")
    parser.add_argument("--split", choices=["val", "test"], default="val")
    parser.add_argument("--tiles", type=int, choices=[1, 2, 3], default=1)
    parser.add_argument("--threads", type=int, default=8)
    parser.add_argument("--output", type=Path, help="write report JSON here instead of replacing the saved report")
    args = parser.parse_args()
    if args.command == "collect":
        frozen = {frozen_settings(profile).tiles_per_side for profile in ("accurate", "fast")}
        if args.split == "test" and args.tiles not in frozen:
            raise SystemExit("Collect test only with a frozen tiling.")
        run_collect(args.split, args.tiles, args.threads)
    elif args.command == "latency":
        run_latency(args.threads)
    elif args.command == "trained":
        if args.model is None:
            parser.error("trained needs --model")
        run_trained(args.model, args.tiles if args.tiles > 1 else 3, args.threads)
    elif args.command == "tune":
        run_tune()
    else:
        run_report(args.output)


if __name__ == "__main__":
    main()
