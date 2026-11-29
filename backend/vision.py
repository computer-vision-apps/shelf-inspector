"""Facing inference shared by the API and offline evaluation."""
import json
from functools import lru_cache

import cv2
import numpy as np

from backend.catalog import DATA, PLANOGRAM, box_points
from backend.geometry import map_points, rectify

BASELINE = "brightness-v1"
CLASSIFIER = "appearance-v1"
FEATURES = ("edges", "chroma", "deep_shadow", "clipped", "tonal_range")


def patches(image):
    for facing in PLANOGRAM["facings"]:
        left, top, right, bottom = facing["box"]
        yield facing, image[top + 12:bottom - 12, left + 12:right - 12]


def baseline(patch):
    gray = cv2.cvtColor(patch, cv2.COLOR_BGR2GRAY)
    return float(np.mean(gray >= 143))


def features(patch):
    gray = cv2.cvtColor(patch, cv2.COLOR_BGR2GRAY)
    hsv = cv2.cvtColor(patch, cv2.COLOR_BGR2HSV)
    low, high = np.percentile(gray, (10, 90))
    return np.array([
        np.mean(cv2.Canny(gray, 38, 90) > 0),
        np.mean(hsv[:, :, 1] >= 62), np.mean(gray < 85),
        np.mean(gray >= 244), (high - low) / 255
    ])


@lru_cache(maxsize=1)
def weights():
    return json.loads((DATA / "appearance-v1.json").read_text(encoding="utf-8"))


def classify(patch):
    model = weights()
    normalized = (features(patch) - model["mean"]) / model["scale"]
    logit = float(normalized @ model["coefficients"] + model["intercept"])
    return float(1 / (1 + np.exp(-np.clip(logit, -40, 40))))


def finding(facing, patch, inverse, detector):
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
        "rectified_polygon": box_points(facing["box"])
    }


def inspect(image, corners, detector):
    canonical, forward, inverse = rectify(image, corners)
    findings = [finding(facing, patch, inverse, detector) for facing, patch in patches(canonical)]
    gray = cv2.cvtColor(canonical, cv2.COLOR_BGR2GRAY)
    return canonical, {
        "forward": forward.tolist(), "inverse": inverse.tolist(),
        "exposure": {"bright_fraction": round(float(np.mean(gray >= 244)), 4),
                     "dark_fraction": round(float(np.mean(gray < 85)), 4)},
        "findings": findings
    }


def inspect_baseline(image, corners):
    return inspect(image, corners, BASELINE)[1]["findings"]
