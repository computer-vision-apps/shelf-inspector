"""A fine-tuned RT-DETR-R18 product detector (ONNX, CPU), used in place of OWLv2 once you have trained one.

The model sees a 640 x 640 input: the tile padded to a square with grey (114) and resized, scaled to [0, 1] with no
mean/std normalisation, as RT-DETR expects. It has one class (a product facing) and no "empty shelf" output, so
the empty-shelf logits are fixed far below any threshold.
"""

from __future__ import annotations

from pathlib import Path
from typing import Any

import cv2
import numpy as np
from numpy.typing import NDArray

from backend.vision.geometry import Image
from backend.vision.owlv2 import RawOutput, decode_boxes

INPUT_SIZE = 640
NO_EMPTY = -40.0


def preprocess(image: Image) -> tuple[NDArray[np.float32], int]:
    height, width = image.shape[:2]
    side = max(height, width)
    square = np.full((side, side, 3), 114, dtype=np.uint8)
    square[:height, :width] = image
    interpolation = cv2.INTER_AREA if side > INPUT_SIZE else cv2.INTER_LINEAR
    resized = cv2.resize(square, (INPUT_SIZE, INPUT_SIZE), interpolation=interpolation)
    rgb = cv2.cvtColor(resized, cv2.COLOR_BGR2RGB).astype(np.float32) / 255.0
    return np.ascontiguousarray(rgb.transpose(2, 0, 1)[None], dtype=np.float32), side


class RtDetr:
    groups: dict[str, list[int]]

    def __init__(self, model: Path, threads: int = 2) -> None:
        import onnxruntime as ort

        options = ort.SessionOptions()
        options.intra_op_num_threads = threads
        self.session: Any = ort.InferenceSession(str(model), options, providers=["CPUExecutionProvider"])
        self.groups = {"product": [0], "empty": [1]}

    def run(self, image: Image) -> RawOutput:
        tensor, side = preprocess(image)
        logits, boxes = self.session.run(None, {"pixel_values": tensor})
        product = logits[0][:, :1].astype(np.float64)
        columns = np.concatenate([product, np.full_like(product, NO_EMPTY)], axis=1)
        return RawOutput(decode_boxes(boxes[0], side), columns, product[:, 0].copy())
