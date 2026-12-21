"""The exported ONNX models on this machine match their manifest and behave sensibly on a real photo.

Skipped when the configured model directory has no ONNX files (CI, or before exporting models).
"""

import hashlib
import json

import cv2
import numpy as np
import pytest

from backend.inspection.shelf import load_profile
from backend.settings import DATA, MODEL_DIR
from backend.vision.products import collect, select

MODELS = MODEL_DIR
pytestmark = [pytest.mark.models,
              pytest.mark.skipif(not (MODELS / "owlv2-image.onnx").is_file(), reason="ONNX models not exported")]


def sha256(path):
    digest = hashlib.sha256()
    with path.open("rb") as handle:
        while chunk := handle.read(1 << 20):
            digest.update(chunk)
    return digest.hexdigest()


def test_files_match_the_manifest_and_the_export_matched_pytorch():
    manifest = json.loads((MODELS / "manifest.json").read_text(encoding="utf-8"))
    for key in ("owlv2", "dinov2"):
        entry = manifest[key]
        assert sha256(MODELS / entry["file"]) == entry["sha256"]
        assert entry["license"] == "Apache-2.0"
    owl = manifest["owlv2"]["max_abs_difference_vs_pytorch"]
    assert owl["pred_boxes"] < 1e-3
    assert owl["class_embeds"] < 1e-3
    assert manifest["owlv2"]["wrapper_logit_difference_vs_transformers"] < 1e-3
    assert manifest["dinov2"]["max_abs_difference_vs_pytorch"] < 1e-3


def test_the_zero_shot_detector_finds_many_products_on_a_stocked_shelf():
    from backend.vision.owlv2 import Owlv2

    detector = Owlv2(MODELS / "owlv2-image.onnx", MODELS / "owlv2-queries.json", threads=4)
    image = cv2.imread(str(DATA / "photos" / "energy-drinks.jpg"))
    settings = load_profile(DATA / "detector-settings.json", "fast", detector.groups)
    detections = select(collect(image, detector, settings.tiles_per_side), settings)
    assert len(detections.products) >= 30
    widths = detections.products[:, 2] - detections.products[:, 0]
    assert np.median(widths) < image.shape[1] / 8


def test_dinov2_gives_identical_crops_identical_embeddings():
    from backend.vision.embedding import Embedder

    image = cv2.imread(str(DATA / "photos" / "candy.jpg"))
    crop = image[200:500, 300:500]
    vectors = Embedder(MODELS / "dinov2-small.onnx", threads=2).embed([crop, crop.copy(), image[700:900, 50:250]])
    assert float(vectors[0] @ vectors[1]) == pytest.approx(1.0, abs=1e-5)
    assert float(vectors[0] @ vectors[2]) < 0.99
