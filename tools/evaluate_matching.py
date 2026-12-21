"""Category matching and constructed mismatch scoring on Commons product crops.

    python -m tools.evaluate_matching tune     # choose the margin on the validation crops
    python -m tools.evaluate_matching report   # score the test crops with the frozen margin

Check each crop against its assigned category and one deliberately different category. The crop categories
come from region rules in backend/evaluation/categories.py.
"""

from __future__ import annotations

import argparse
import json
import random
from datetime import UTC, datetime
from pathlib import Path
from typing import Any

import numpy as np

from backend.settings import DATA
from backend.vision.matching import Gallery, is_misplaced, match_categories

GALLERY = DATA / "gallery"
SETTINGS = DATA / "matching-settings.json"
SEED = 20261201
MARGINS = tuple(round(value, 2) for value in np.arange(0.0, 0.21, 0.02))


def heldout(split: str) -> tuple[np.ndarray[Any, Any], list[str]]:
    with np.load(GALLERY / "heldout-v1.npz", allow_pickle=False) as data:
        chosen = data["splits"] == split
        return data["embeddings"][chosen], [str(label) for label in data["labels"][chosen]]


def evaluate(split: str, margin: float) -> dict[str, Any]:
    gallery = Gallery.load(GALLERY / "gallery-v1.npz")
    embeddings, truth = heldout(split)
    rng = random.Random(SEED)  # noqa: S311 - reproducible sampling, not security
    wrong = [rng.choice([c for c in gallery.categories if c != label]) for label in truth]
    placed = match_categories(embeddings, gallery, truth)
    misplaced = match_categories(embeddings, gallery, wrong)
    false_flags = sum(is_misplaced(m, e, margin) for m, e in zip(placed, truth, strict=True))
    caught = sum(is_misplaced(m, e, margin) for m, e in zip(misplaced, wrong, strict=True))
    accuracy = {category: round(float(np.mean([m.best == t for m, t in zip(placed, truth, strict=True)
                                               if t == category])), 4)
                for category in sorted(set(truth))}
    precision = caught / max(caught + false_flags, 1)
    recall = caught / max(len(truth), 1)
    return {"crops": len(truth), "per_category_counts": {c: truth.count(c) for c in sorted(set(truth))},
            "top1_accuracy": round(float(np.mean([m.best == t for m, t in zip(placed, truth, strict=True)])), 4),
            "top1_accuracy_by_category": accuracy,
            "raw_counts": {"true_flags": caught, "false_flags": false_flags,
                           "missed_constructed_mismatches": len(truth) - caught,
                           "quiet_correct_slots": len(truth) - false_flags},
            "abstentions": 0,
            "misplaced_precision": round(precision, 4), "misplaced_recall": round(recall, 4),
            "false_flag_rate_on_correctly_placed": round(false_flags / max(len(truth), 1), 4),
            "f1": round(2 * precision * recall / max(precision + recall, 1e-9), 4), "margin": margin}


def run_tune() -> None:
    table = {str(margin): evaluate("val", margin) for margin in MARGINS}
    best_f1 = max(table.values(), key=lambda row: row["f1"])["margin"]
    # The app's default: the smallest margin whose false-flag rate on validation is at most 10%, so a reviewer is
    # not buried in flags. Declared after the first test run (which used best_f1); both points are reported.
    quiet = min(row["margin"] for row in table.values() if row["false_flag_rate_on_correctly_placed"] <= 0.10)
    SETTINGS.write_text(json.dumps({"margin": quiet, "k": 3, "chosen_on": "validation crops (drinks, pantry)",
                                    "operating_points": {"best_f1": best_f1, "low_false_flags": quiet},
                                    "rule": "app margin: smallest margin with a validation false-flag rate <= 10%",
                                    "date": datetime.now(UTC).date().isoformat(),
                                    "tuning_table": table}, indent=1) + "\n", encoding="utf-8",
                        newline="\n")
    for margin, row in table.items():
        print(margin, row["f1"], row["misplaced_recall"], row["false_flag_rate_on_correctly_placed"])
    print("best F1 margin:", best_f1, "app margin:", quiet)


def run_report(output: Path | None = None) -> None:
    points = json.loads(SETTINGS.read_text(encoding="utf-8"))["operating_points"]
    result = {name: evaluate("test", margin) for name, margin in points.items()}
    crops = json.loads((GALLERY / "crops-v1.json").read_text(encoding="utf-8"))["crops"]
    photos = sorted({row["photo"] for row in crops if row["use"] == "test"})
    report = {"dataset": "Constructed mismatch pairs from Commons product crops",
              "unique_photos": len(photos), "photos": photos,
              "gallery": "40 reference crops per category: drinks, snacks, pantry, household",
              "labels": "program-derived crop categories and deliberately mismatched slot categories",
              "embedding": "DINOv2 small, CLS token, cosine similarity, mean of top-3 per category",
              "operating_points": result, "app_uses": "low_false_flags",
              "note": "best_f1 was scored first; low_false_flags was then chosen on validation alone and scored once.",
              "date": datetime.now(UTC).date().isoformat()}
    out = output or DATA / "results" / "matching-commons-test.json"
    out.write_text(json.dumps(report, indent=1) + "\n", encoding="utf-8", newline="\n")
    print(json.dumps(report, indent=1))


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("command", choices=["tune", "report"])
    parser.add_argument("--output", type=Path, help="write report JSON here instead of replacing the saved report")
    args = parser.parse_args()
    if args.command == "report":
        run_report(args.output)
    else:
        run_tune()


if __name__ == "__main__":
    main()
