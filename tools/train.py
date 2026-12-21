"""Fit a regularized logistic classifier using training scenes only."""
import hashlib
import json

import cv2
import numpy as np

from backend.inspection.catalog import scene_manifest
from backend.settings import DATA
from backend.vision.facings import CLASSIFIER, FEATURES, features, patches
from backend.vision.geometry import rectify


def load_fixture(scene):
    data = (DATA / scene["path"]).read_bytes()
    if hashlib.sha256(data).hexdigest() != scene["sha256"]:
        raise ValueError("Fixture checksum mismatch")
    return cv2.imdecode(np.frombuffer(data, np.uint8), cv2.IMREAD_COLOR)


def train():
    values, labels, groups = [], [], []
    for scene in scene_manifest()["scenes"]:
        if scene["split"] != "train":
            continue
        groups.append(scene["scene"])
        crop, _, _ = rectify(load_fixture(scene), scene["corners"])
        for (_, patch), truth in zip(patches(crop), scene["truth"], strict=True):
            values.append(features(patch))
            labels.append(truth["label"] == "gap")
    mean = np.mean(values, axis=0)
    scale = np.maximum(np.std(values, axis=0), 1e-6)
    design = (np.asarray(values) - mean) / scale
    coefficients = np.zeros(len(FEATURES))
    intercept = 0.0
    for _ in range(650):
        residual = 1 / (1 + np.exp(-(design @ coefficients + intercept))) - labels
        coefficients -= .15 * (design.T @ residual / len(labels) + .035 * coefficients)
        intercept -= .15 * float(residual.mean())
    return {"version": CLASSIFIER, "features": FEATURES, "mean": mean.tolist(), "scale": scale.tolist(),
            "coefficients": coefficients.tolist(), "intercept": intercept, "train_scenes": sorted(set(groups)),
            "train_facings": len(labels), "threshold": 0.5}


if __name__ == "__main__":
    cv2.setNumThreads(1)
    model = train()
    (DATA / "appearance-v1.json").write_text(json.dumps(model, indent=2) + "\n", encoding="utf-8")
