"""Image embeddings for product crops with DINOv2-small (ONNX, CPU).

Each crop is padded to a square with its mean colour (so a tall bottle keeps its shape), resized to 224 x 224 and
normalized with the ImageNet statistics DINOv2 was trained with. The model returns the 384-value CLS embedding;
`embed` scales every row to unit length so a dot product is the cosine similarity.
"""

from __future__ import annotations

from pathlib import Path
from typing import Any

import cv2
import numpy as np
from numpy.typing import NDArray

from backend.vision.geometry import Image

INPUT_SIZE = 224
MEAN = np.array([0.485, 0.456, 0.406], dtype=np.float32)
STD = np.array([0.229, 0.224, 0.225], dtype=np.float32)
BATCH = 16

Embeddings = NDArray[np.float32]


def prepare_crop(crop: Image) -> NDArray[np.float32]:
    height, width = crop.shape[:2]
    side = max(height, width, 1)
    fill = crop.reshape(-1, 3).mean(axis=0) if crop.size else np.zeros(3)
    square = np.empty((side, side, 3), dtype=np.uint8)
    square[:] = fill.astype(np.uint8)
    top, left = (side - height) // 2, (side - width) // 2
    square[top:top + height, left:left + width] = crop
    resized = cv2.resize(square, (INPUT_SIZE, INPUT_SIZE), interpolation=cv2.INTER_AREA)
    rgb = cv2.cvtColor(resized, cv2.COLOR_BGR2RGB).astype(np.float32) / 255.0
    return ((rgb - MEAN) / STD).transpose(2, 0, 1)


def normalize(vectors: NDArray[np.floating[Any]]) -> Embeddings:
    norms = np.linalg.norm(vectors, axis=1, keepdims=True)
    result: Embeddings = (vectors / np.maximum(norms, 1e-12)).astype(np.float32)
    return result


class Embedder:
    def __init__(self, model: Path, threads: int = 2) -> None:
        import onnxruntime as ort

        options = ort.SessionOptions()
        options.intra_op_num_threads = threads
        options.inter_op_num_threads = 1
        self.session: Any = ort.InferenceSession(str(model), options, providers=["CPUExecutionProvider"])

    def embed(self, crops: list[Image]) -> Embeddings:
        if not crops:
            return np.zeros((0, 384), dtype=np.float32)
        outputs = []
        for start in range(0, len(crops), BATCH):
            batch = np.stack([prepare_crop(crop) for crop in crops[start:start + BATCH]]).astype(np.float32)
            outputs.append(self.session.run(None, {"pixel_values": batch})[0])
        return normalize(np.concatenate(outputs, axis=0))
