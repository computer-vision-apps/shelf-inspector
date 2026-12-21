"""Real shelf photos: products -> rows -> gap candidates, as reviewable findings.

The photo is analysed as uploaded unless the four corners mark a smaller shelf region; then that region is warped
to a front-on view first (the same homography as the fixture shelf, with an aspect-preserving canvas) and every box
is mapped back to the source photo with the inverse matrix.
"""

from __future__ import annotations

import json
import math
from dataclasses import dataclass, replace
from functools import cached_property
from pathlib import Path
from time import perf_counter
from typing import Any

import cv2
import numpy as np

from backend.inspection.planogram import Planogram
from backend.settings import DATA, JsonDict
from backend.vision.boxes import Boxes
from backend.vision.embedding import Embedder
from backend.vision.gaps import Gap, GapSettings, ShelfScene, find_gaps
from backend.vision.geometry import Image, Matrix, Point, box_points, map_points
from backend.vision.matching import Gallery, Match, is_misplaced, match_categories
from backend.vision.media import preview
from backend.vision.owlv2 import Owlv2
from backend.vision.products import Detections, DetectorSettings, collect, select
from backend.vision.rows import Row, cluster_rows

SHELF_DETECTOR = "owlv2-zero-shot"
MAX_CANVAS = 2000


class ModelsMissing(RuntimeError):
    """The exported ONNX files are not on this machine (run `python -m tools.export_models`)."""


def load_profile(path: Path, profile: str, groups: dict[str, list[int]]) -> DetectorSettings:
    """Detector settings frozen on the validation split (see tools/evaluate_products.py)."""
    data = json.loads(path.read_text(encoding="utf-8"))["profiles"][profile]
    return DetectorSettings(tiles_per_side=data["tiles_per_side"], scoring=data["scoring"],
                            threshold=data["threshold"], nms_iou=data["nms_iou"],
                            max_area_fraction=data["max_area_fraction"],
                            container_suppression=data["container_suppression"],
                            empty_threshold=data["empty_threshold"], groups=groups)


@dataclass
class ShelfModels:
    """Loads the detector on first use so the service starts quickly and works without the models."""

    directory: Path
    threads: int = 4
    profile: str = "accurate"

    @cached_property
    def detector(self) -> Owlv2:
        model, queries = self.directory / "owlv2-image.onnx", self.directory / "owlv2-queries.json"
        if not (model.is_file() and queries.is_file()):
            raise ModelsMissing("models-missing")
        return Owlv2(model, queries, self.threads)

    @property
    def available(self) -> bool:
        return all((self.directory / name).is_file() for name in ("owlv2-image.onnx", "owlv2-queries.json"))

    @cached_property
    def settings(self) -> DetectorSettings:
        return load_profile(DATA / "detector-settings.json", self.profile, self.detector.groups)

    @cached_property
    def embedder(self) -> Embedder:
        model = self.directory / "dinov2-small.onnx"
        if not model.is_file():
            raise ModelsMissing("models-missing")
        return Embedder(model, self.threads)

    @cached_property
    def gallery(self) -> Gallery:
        return Gallery.load(DATA / "gallery" / "gallery-v1.npz")

    @cached_property
    def margin(self) -> float:
        value: float = json.loads((DATA / "matching-settings.json").read_text(encoding="utf-8"))["margin"]
        return value

    @cached_property
    def gap_settings(self) -> GapSettings:
        """Gap-finder options frozen on the validation photos (see tools/evaluate_gaps.py)."""
        values = json.loads((DATA / "gap-settings.json").read_text(encoding="utf-8"))["profiles"][self.profile]
        return replace(GapSettings(), **values)


def is_full_frame(corners: list[Point], width: int, height: int) -> bool:
    expected = [(0, 0), (width - 1, 0), (width - 1, height - 1), (0, height - 1)]
    return all(math.dist(a, b) <= 2 for a, b in zip(corners, expected, strict=True))


def working_view(image: Image, corners: list[Point]) -> tuple[Image, Matrix | None]:
    """The photo itself, or the marked shelf region warped front-on. Returns the forward matrix when warped."""
    height, width = image.shape[:2]
    if is_full_frame(corners, width, height):
        return image, None
    tl, tr, br, bl = (np.asarray(point, dtype=np.float64) for point in corners)
    target_w = max(np.linalg.norm(tr - tl), np.linalg.norm(br - bl))
    target_h = max(np.linalg.norm(bl - tl), np.linalg.norm(br - tr))
    scale = min(1.0, MAX_CANVAS / max(target_w, target_h))
    size = (max(64, round(target_w * scale)), max(64, round(target_h * scale)))
    target = np.asarray([(0, 0), (size[0] - 1, 0), (size[0] - 1, size[1] - 1), (0, size[1] - 1)], dtype=np.float32)
    source = np.asarray(corners, dtype=np.float32)
    forward = np.asarray(cv2.getPerspectiveTransform(source, target), dtype=np.float64)
    warped = np.asarray(cv2.warpPerspective(image, forward, size), dtype=np.uint8)
    return warped, forward


def to_source(boxes: Boxes, inverse: Matrix | None) -> list[list[list[float]]]:
    polygons = []
    for box in boxes:
        corners = box_points(box)
        points = map_points(corners, inverse) if inverse is not None else np.asarray(corners)
        polygons.append(np.round(points, 2).tolist())
    return polygons


def gap_finding(index: int, gap: Gap, polygon: list[list[float]], role: str) -> JsonDict:
    return {"id": f"{role}-G{index}", "facing_id": f"G{index}", "kind": "gap", "category": None,
            "row": gap.row, "score": gap.score, "prediction": "gap", "uncertain": gap.uncertain,
            "reason": gap.reason, "evidence": list(gap.evidence), "width_ratio": gap.width_ratio,
            "source_polygon": polygon, "rectified_polygon": [list(point) for point in box_points(gap.box)]}


def row_of(index: int, rows: list[Row]) -> int:
    return next((row.index for row in rows if index in row.members), -1)


def misplaced_findings(view: Image, detections: Detections, rows: list[Row], context: MatchContext
                       ) -> list[JsonDict]:
    """Products whose crop looks more like another category than the one the planogram expects here."""
    planogram, models, inverse, role = context
    products, scores = detections.products, detections.product_scores
    if not len(products):
        return []
    expected = planogram.expected(products, float(view.shape[1]))
    crops = [view[int(y1):int(y2), int(x1):int(x2)] for x1, y1, x2, y2 in products]
    matches = match_categories(models.embedder.embed(crops), models.gallery, expected)
    polygons = to_source(products, inverse)
    findings, number = [], 0
    for index, (found, wanted) in enumerate(zip(matches, expected, strict=True)):
        if not is_misplaced(found, wanted, models.margin):
            continue
        number += 1
        findings.append(misplaced_finding(number, found, wanted, (polygons[index], products[index]), role=role)
                        | {"row": row_of(index, rows), "detection_score": round(float(scores[index]), 4)})
    return findings


def misplaced_finding(number: int, found: Match, expected: str, shape: tuple[list[list[float]], Any], *,
                      role: str) -> JsonDict:
    polygon, box = shape
    return {"id": f"{role}-P{number}", "facing_id": f"P{number}", "kind": "misplaced", "category": expected,
            "matched_category": found.best, "score": round(found.best_score, 4), "prediction": "occupied",
            "uncertain": found.margin < 0.05, "reason": "category-mismatch", "evidence": [found.best],
            "margin": round(found.margin, 4), "source_polygon": polygon,
            "rectified_polygon": [list(point) for point in box_points(box)]}


MatchContext = tuple[Planogram, "ShelfModels", Matrix | None, str]


def analyze_photo(image: Image, corners: list[Point], role: str, models: ShelfModels, *,
                  planogram: Planogram | None = None) -> tuple[JsonDict, Any]:
    """Returns the frame report and the working view (for its preview)."""
    start = perf_counter()
    view, forward = working_view(image, corners)
    inverse = np.linalg.inv(forward) if forward is not None else None
    settings = models.settings
    detections = select(collect(view, models.detector, settings.tiles_per_side), settings)
    rows = cluster_rows(detections.products, anchor=models.gap_settings.row_anchor)
    scene = ShelfScene(view, detections.products, detections.product_scores, detections.empty,
                       detections.empty_scores, settings.threshold, models.gap_settings)
    gaps = sorted(find_gaps(scene, rows), key=lambda gap: (gap.row if gap.row >= 0 else 1e9, gap.box[0]))
    gap_boxes = np.asarray([gap.box for gap in gaps], dtype=np.float64).reshape(-1, 4)
    polygons = to_source(gap_boxes, inverse)
    findings = [gap_finding(number, gap, polygon, role)
                for number, (gap, polygon) in enumerate(zip(gaps, polygons, strict=True), start=1)]
    if planogram is not None:
        findings += misplaced_findings(view, detections, rows, (planogram, models, inverse, role))
    gray = cv2.cvtColor(view, cv2.COLOR_BGR2GRAY)
    report = {
        "findings": findings,
        "products": [{"source_polygon": polygon, "rectified_box": [round(v, 1) for v in box.tolist()],
                      "score": round(float(score), 4)}
                     for polygon, box, score in zip(to_source(detections.products, inverse), detections.products,
                                                    detections.product_scores, strict=True)],
        "rows": len(rows), "rectified_size": [int(view.shape[1]), int(view.shape[0])],
        "forward": forward.tolist() if forward is not None else None,
        "exposure": {"bright_fraction": round(float(np.mean(gray >= 244)), 4),
                     "dark_fraction": round(float(np.mean(gray < 85)), 4)},
        "detector_passes": settings.tiles_per_side ** 2,
        "inference_ms": round((perf_counter() - start) * 1000, 1),
    }
    return report, view


def shelf_previews(image: Image, corners: list[Point], view: Image, role: str) -> dict[tuple[str, str], bytes]:
    height, width = image.shape[:2]
    mask = None if is_full_frame(corners, width, height) else corners
    return {(role, "source"): preview(image, mask), (role, "rectified"): preview(view)}
