"""SKU-110K annotations and the frozen evaluation subsets.

The images live in the git-ignored `.cache/datasets/sku110k` (see `python -m tools.fetch_sku110k`). The subsets in
`data/datasets/sku110k-eval.json` were drawn once with a fixed seed before any tuning: `val` is for choosing
prompts and thresholds, `test` is only scored with frozen settings.
"""

from __future__ import annotations

import csv
import json
import random
from collections import defaultdict
from pathlib import Path

import numpy as np

from backend.settings import DATA, ROOT
from backend.vision.boxes import Boxes

CACHE = ROOT / ".cache" / "datasets" / "sku110k"
SUBSETS = DATA / "datasets" / "sku110k-eval.json"
SEED = 20261130
SIZES = {"val": 40, "test": 120}


def load_boxes(split: str, folder: Path = CACHE) -> dict[str, Boxes]:
    """image name -> (N, 4) product boxes in source pixels."""
    rows: dict[str, list[list[float]]] = defaultdict(list)
    with (folder / "annotations" / f"annotations_{split}.csv").open(encoding="utf-8", newline="") as handle:
        for name, x1, y1, x2, y2, *_ in csv.reader(handle):
            rows[name].append([float(x1), float(y1), float(x2), float(y2)])
    return {name: np.asarray(boxes, dtype=np.float64) for name, boxes in rows.items()}


def draw_subset(names: list[str], size: int, seed: int) -> list[str]:
    sample = random.Random(seed).sample(sorted(names), size)  # noqa: S311 - reproducible sampling, not security
    return sorted(sample, key=lambda name: int(name.split("_")[1][:-4]))


def frozen_subset(split: str) -> list[str]:
    subsets: dict[str, list[str]] = json.loads(SUBSETS.read_text(encoding="utf-8"))["subsets"]
    return subsets[split]
