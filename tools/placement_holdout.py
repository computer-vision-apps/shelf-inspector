"""Freeze future shelf photos before tuning, then compare blind labels with ordinary inspection exports."""

from __future__ import annotations

import argparse
import hashlib
import json
from collections import Counter
from collections.abc import Iterable, Mapping
from datetime import date
from pathlib import Path
from typing import Annotated, Literal

import numpy as np
from pydantic import BaseModel, ConfigDict, Field, FiniteFloat, TypeAdapter, model_validator

from backend.inspection.planogram import Category
from backend.settings import DATA
from backend.vision.boxes import iou_matrix

Digest = Annotated[str, Field(pattern=r"^[0-9a-f]{64}$")]
Nonempty = Annotated[str, Field(min_length=1, max_length=200)]
Point = tuple[FiniteFloat, FiniteFloat]
Box = tuple[FiniteFloat, FiniteFloat, FiniteFloat, FiniteFloat]
Quad = tuple[Point, Point, Point, Point]
Outcome = Literal["tp", "fp", "tn", "fn", "abstain_violation", "abstain_compliant"]
OUTCOMES: tuple[Outcome, ...] = ("tp", "fp", "tn", "fn", "abstain_violation", "abstain_compliant")


class Capture(BaseModel):
    model_config = ConfigDict(extra="forbid")
    sha256: Digest
    bay: Nonempty
    captured_on: date
    source: Nonempty
    rights: Nonempty
    layout_id: Annotated[str, Field(pattern=r"^[a-z0-9-]{3,40}$")] | None = None
    layout_sha256: Digest | None = None

    @model_validator(mode="after")
    def layout_pair(self) -> Capture:
        if (self.layout_id is None) != (self.layout_sha256 is None):
            raise ValueError("provide both the layout id and its hash")
        return self


class Holdout(BaseModel):
    model_config = ConfigDict(extra="forbid")
    version: Literal[1]
    frozen_on: date
    captures: Annotated[list[Capture], Field(min_length=1)]

    @model_validator(mode="after")
    def unique(self) -> Holdout:
        if len({capture.sha256 for capture in self.captures}) != len(self.captures):
            raise ValueError("each photo hash must appear exactly once")
        if any(capture.captured_on > self.frozen_on for capture in self.captures):
            raise ValueError("a photo cannot be captured after the freeze")
        return self


class Facing(BaseModel):
    model_config = ConfigDict(extra="forbid")
    box: Box
    observed: Category | None
    expected: Category | None

    @model_validator(mode="after")
    def valid_box(self) -> Facing:
        x1, y1, x2, y2 = self.box
        if not (0 <= x1 < x2 and 0 <= y1 < y2):
            raise ValueError("a facing box must have positive width and height in source pixels")
        return self


class Labels(BaseModel):
    model_config = ConfigDict(extra="forbid")
    sha256: Digest
    labeler: Nonempty
    blind: Literal[True]
    facings: list[Facing]


class Product(BaseModel):
    source_polygon: Quad
    score: FiniteFloat


class Finding(BaseModel):
    kind: str
    source_polygon: Quad


class Frame(BaseModel):
    sha256: Digest
    width: Annotated[int, Field(gt=0)]
    height: Annotated[int, Field(gt=0)]
    products: list[Product]
    findings: list[Finding]


class Inspection(BaseModel):
    planogram: str
    detector: Literal["owlv2-zero-shot"]
    frames: list[Frame]


def prior_photos() -> set[str]:
    licensed = json.loads((DATA / "photos" / "photos.json").read_text(encoding="utf-8"))
    synthetic = json.loads((DATA / "scenes-v1.json").read_text(encoding="utf-8"))
    return {row["sha256"] for row in licensed["photos"] + synthetic["scenes"]}


def check_unused(holdout: Holdout, used: set[str]) -> None:
    if used.intersection(capture.sha256 for capture in holdout.captures):
        raise ValueError("holdout contains photo bytes already used for reference, tuning or evaluation")


def freeze(holdout: Holdout, target: Path, used: set[str]) -> None:
    check_unused(holdout, used)
    with target.open("x", encoding="utf-8", newline="\n") as output:
        output.write(holdout.model_dump_json(indent=2) + "\n")


def prediction_boxes(products: Iterable[Product]) -> np.ndarray[tuple[int, ...], np.dtype[np.float64]]:
    boxes = []
    for product in products:
        x, y = zip(*product.source_polygon, strict=True)
        boxes.append((min(x), min(y), max(x), max(y)))
    return np.asarray(boxes, dtype=np.float64).reshape(-1, 4)


def assign(frame: Frame, labels: Labels) -> tuple[dict[int, Quad], set[Quad]]:
    if any(face.box[2] > frame.width or face.box[3] > frame.height for face in labels.facings):
        raise ValueError("a facing box is outside the exported photo dimensions")
    products = sorted(frame.products, key=lambda product: product.score, reverse=True)
    overlaps = iou_matrix(prediction_boxes(products), np.asarray([face.box for face in labels.facings],
                                                                dtype=np.float64).reshape(-1, 4))
    flags = {item.source_polygon for item in frame.findings if item.kind == "misplaced"}
    if flags - {product.source_polygon for product in products}:
        raise ValueError("an exported flag does not correspond to a detected product")
    matches = {}
    for product, row in zip(products, overlaps, strict=True):
        candidates = np.argsort(-row, kind="stable")
        index = next((int(i) for i in candidates if row[i] >= 0.5 and i not in matches), None)
        if index is not None:
            matches[index] = product.source_polygon
    return matches, flags


def outcome(face: Facing, matched: Quad | None, flags: set[Quad]) -> Outcome:
    violation = face.observed != face.expected
    if matched is None or face.expected == "other":
        return "abstain_violation" if violation else "abstain_compliant"
    if matched in flags:
        return "tp" if violation else "fp"
    return "fn" if violation else "tn"


def tally(frame: Frame, labels: Labels) -> tuple[dict[str, Counter[Outcome]], int, int]:
    matched, flags = assign(frame, labels)
    counts: dict[str, Counter[Outcome]] = {}
    ignored = 0
    for index, face in enumerate(labels.facings):
        if face.observed is None or face.expected is None:
            ignored += 1
        else:
            counts.setdefault(face.observed, Counter())[outcome(face, matched.get(index), flags)] += 1
    return counts, ignored, len(flags.difference(matched.values()))


def ratio(numerator: int, denominator: int) -> float | None:
    return numerator / denominator if denominator else None


def complete(expected: set[str], digests: Iterable[str]) -> bool:
    observed = list(digests)
    return set(observed) == expected and len(observed) == len(expected)


def checked_frames(holdout: Holdout, inspections: list[Inspection]) -> dict[str, Frame]:
    captures = {capture.sha256: capture for capture in holdout.captures}
    frames = [(frame, inspection.planogram) for inspection in inspections for frame in inspection.frames]
    if not complete(set(captures), (frame.sha256 for frame, _ in frames)):
        raise ValueError("the exports must cover every frozen photo exactly once")
    if any(captures[frame.sha256].layout_id != layout for frame, layout in frames):
        raise ValueError("an export used a different layout from the frozen manifest")
    return {frame.sha256: frame for frame, _ in frames}


def counts_json(counts: Mapping[Outcome, int]) -> dict[Outcome, int]:
    return {key: counts.get(key, 0) for key in OUTCOMES}


def score(holdout: Holdout, labels: object, exports: object) -> dict[str, object]:
    annotations = TypeAdapter(list[Labels]).validate_python(labels)
    inspections = TypeAdapter(list[Inspection]).validate_python(exports)
    if not complete({capture.sha256 for capture in holdout.captures}, (label.sha256 for label in annotations)):
        raise ValueError("blind labels must cover every frozen photo exactly once")
    frames = checked_frames(holdout, inspections)
    grouped: dict[str, Counter[Outcome]] = {}
    ignored = unmatched = 0
    for label in annotations:
        counts, skip, extra = tally(frames[label.sha256], label)
        ignored += skip
        unmatched += extra
        for category, count in counts.items():
            grouped.setdefault(category, Counter()).update(count)
    overall: Counter[Outcome] = Counter()
    for count in grouped.values():
        overall.update(count)
    return {"photos": len(frames), "facings": overall.total() + ignored, "ignored_facings": ignored,
            "overall": counts_json(overall), "unmatched_flags": unmatched,
            "by_observed_category": {name: counts_json(count) for name, count in sorted(grouped.items())},
            "precision": ratio(overall["tp"], overall["tp"] + overall["fp"] + unmatched),
            "recall": ratio(overall["tp"], overall["tp"] + overall["fn"] + overall["abstain_violation"])}


def verify_layouts(holdout: Holdout, folder: Path | None) -> None:
    for layout, digest in {(photo.layout_id, photo.layout_sha256) for photo in holdout.captures}:
        if layout is None:
            continue
        if folder is None:
            raise ValueError("supply --layouts to verify the frozen planograms")
        with (folder / f"{layout}.json").open("rb") as handle:
            if hashlib.file_digest(handle, "sha256").hexdigest() != digest:
                raise ValueError(f"{layout}: layout SHA-256 differs from the freeze")


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("command", choices=("freeze", "score"))
    parser.add_argument("manifest", type=Path, help="candidate manifest for freeze, frozen manifest for score")
    parser.add_argument("--output", type=Path, help="new, private manifest path for freeze")
    parser.add_argument("--labels", type=Path, help="independent labels JSON")
    parser.add_argument("--exports", type=Path, nargs="+", help="inspection export JSON files")
    parser.add_argument("--layouts", type=Path, help="folder containing the frozen layout files")
    args = parser.parse_args()
    try:
        holdout = Holdout.model_validate_json(args.manifest.read_bytes())
        used = prior_photos()
        verify_layouts(holdout, args.layouts)
        if args.command == "freeze" and args.output:
            freeze(holdout, args.output, used)
            print(f"Froze {len(holdout.captures)} photos.")
        elif args.command == "score" and args.labels and args.exports:
            check_unused(holdout, used)
            labels = json.loads(args.labels.read_bytes())
            exports = [json.loads(path.read_bytes()) for path in args.exports]
            print(json.dumps(score(holdout, labels, exports), indent=2))
        else:
            parser.error("freeze requires --output. score requires --labels and --exports.")
    except (ValueError, OSError) as error:
        raise SystemExit(str(error)) from error


if __name__ == "__main__":
    main()
