"""Fixed-facing scoring for the three-facing fixture shelf: the brightness and appearance baselines.

These two scorers only look at pixel statistics inside known facing boxes of a rectified 720 x 360 shelf row. They
remain as labeled baselines for the synthetic fixtures; real photos go through the product detector.
"""

import json
from collections.abc import Iterator, Sequence
from functools import cache
from typing import Final, Literal

import cv2
import numpy as np
from numpy.typing import NDArray

from backend.settings import DATA, JsonDict
from backend.vision.geometry import Image, Matrix, Point, box_points, map_points, rectify

BASELINE: Final = "brightness-v1"
CLASSIFIER: Final = "appearance-v1"
FEATURES = ("edges", "chroma", "deep_shadow", "clipped", "tonal_range")
FacingDetector = Literal["brightness-v1", "appearance-v1"]

LAYOUT: JsonDict = json.loads((DATA / "planogram-v1.json").read_text(encoding="utf-8"))


def patches(image: Image) -> Iterator[tuple[JsonDict, Image]]:
    for facing in LAYOUT["facings"]:
        left, top, right, bottom = facing["box"]
        yield facing, image[top + 12:bottom - 12, left + 12:right - 12]


def baseline(patch: Image) -> float:
    gray = cv2.cvtColor(patch, cv2.COLOR_BGR2GRAY)
    return float(np.mean(gray >= 143))


def features(patch: Image) -> NDArray[np.float64]:
    gray = cv2.cvtColor(patch, cv2.COLOR_BGR2GRAY)
    hsv = cv2.cvtColor(patch, cv2.COLOR_BGR2HSV)
    low, high = np.percentile(gray, (10, 90))
    return np.array([
        np.mean(cv2.Canny(gray, 38, 90) > 0),
        np.mean(hsv[:, :, 1] >= 62), np.mean(gray < 85),
        np.mean(gray >= 244), (high - low) / 255,
    ], dtype=np.float64)


@cache
def weights() -> JsonDict:
    model: JsonDict = json.loads((DATA / "appearance-v1.json").read_text(encoding="utf-8"))
    return model


def classify(patch: Image) -> float:
    model = weights()
    normalized = (features(patch) - model["mean"]) / model["scale"]
    logit = float(normalized @ model["coefficients"] + model["intercept"])
    return float(1 / (1 + np.exp(-np.clip(logit, -40, 40))))


def finding(facing: JsonDict, patch: Image, inverse: Matrix, detector: FacingDetector) -> JsonDict:
    gray = cv2.cvtColor(patch, cv2.COLOR_BGR2GRAY)
    glare = np.mean(gray >= 244) >= 0.12
    shadow = np.mean(gray < 115) >= 0.6
    score = baseline(patch) if detector == BASELINE else classify(patch)
    threshold = 0.73 if detector == BASELINE else 0.5
    near = abs(score - threshold) <= 0.12
    reason = "glare" if glare else "shadow" if shadow else "boundary" if near else "visual-only"
    return {
        "id": facing["id"], "category": facing["category"], "score": round(score, 4),
        "prediction": "gap" if score >= threshold else "occupied",
        "uncertain": bool(glare or shadow or near), "reason": reason,
        "source_polygon": map_points(box_points(facing["box"]), inverse).round(4).tolist(),
        "rectified_polygon": box_points(facing["box"]),
    }


def inspect(image: Image, corners: Sequence[Point], detector: FacingDetector) -> tuple[Image, JsonDict]:
    canonical, forward, inverse = rectify(image, corners)
    findings = [finding(facing, patch, inverse, detector) for facing, patch in patches(canonical)]
    gray = cv2.cvtColor(canonical, cv2.COLOR_BGR2GRAY)
    return canonical, {
        "forward": forward.tolist(), "inverse": inverse.tolist(),
        "exposure": {"bright_fraction": round(float(np.mean(gray >= 244)), 4),
                     "dark_fraction": round(float(np.mean(gray < 85)), 4)},
        "findings": findings,
    }


def inspect_baseline(image: Image, corners: Sequence[Point]) -> list[JsonDict]:
    findings: list[JsonDict] = inspect(image, corners, BASELINE)[1]["findings"]
    return findings
