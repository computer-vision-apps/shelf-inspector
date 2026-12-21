"""OWLv2 open-vocabulary detection on the CPU with onnxruntime.

The ONNX file holds only the image path of `google/owlv2-base-patch16-ensemble`: the ViT-B/16 image encoder plus
the box, class-embedding and objectness heads. Text prompts are encoded once at export time; their normalized
embeddings live in `models/owlv2-queries.json`. A prompt's logit for patch p is

    logit[p, q] = (class_embed[p] . query[q] + shift[p]) * scale[p]

which is exactly what `Owlv2ClassPredictionHead` computes in transformers.
"""

from __future__ import annotations

import json
from dataclasses import dataclass
from pathlib import Path
from typing import Any

import cv2
import numpy as np
from numpy.typing import NDArray

from backend.vision.boxes import Boxes, Scores
from backend.vision.geometry import Image

INPUT_SIZE = 960
MEAN = np.array([0.48145466, 0.4578275, 0.40821073], dtype=np.float32)
STD = np.array([0.26862954, 0.26130258, 0.27577711], dtype=np.float32)
PAD_VALUE = 128  # the official processor pads with 0.5 after rescaling to [0, 1]


def preprocess(image: Image) -> tuple[NDArray[np.float32], int]:
    """BGR image -> (1, 3, 960, 960) float tensor and the side of the padded square in source pixels.

    The image is padded at the bottom and right to a square, then resized, so box coordinates scale back with one
    factor.
    """
    height, width = image.shape[:2]
    side = max(height, width)
    square = np.full((side, side, 3), PAD_VALUE, dtype=np.uint8)
    square[:height, :width] = image
    interpolation = cv2.INTER_AREA if side > INPUT_SIZE else cv2.INTER_LINEAR
    resized = cv2.resize(square, (INPUT_SIZE, INPUT_SIZE), interpolation=interpolation)
    rgb = cv2.cvtColor(resized, cv2.COLOR_BGR2RGB).astype(np.float32) / 255.0
    tensor = ((rgb - MEAN) / STD).transpose(2, 0, 1)[None]
    return np.ascontiguousarray(tensor, dtype=np.float32), side


def decode_boxes(pred_boxes: NDArray[np.float32], side: int) -> Boxes:
    """(N, 4) normalized centre-size boxes on the padded square -> corner boxes in source pixels."""
    centre = pred_boxes[:, :2].astype(np.float64) * side
    size = pred_boxes[:, 2:].astype(np.float64) * side
    return np.concatenate([centre - size / 2, centre + size / 2], axis=1)


def sigmoid(values: NDArray[np.float64]) -> NDArray[np.float64]:
    result: NDArray[np.float64] = 1.0 / (1.0 + np.exp(-np.clip(values, -40, 40)))
    return result


@dataclass(frozen=True)
class RawOutput:
    """Per-patch outputs for one 960 x 960 input: 3,600 candidate boxes in source pixels."""

    boxes: Boxes
    logits: NDArray[np.float64]  # (patches, prompts)
    objectness: NDArray[np.float64]  # (patches,)


class Owlv2:
    """Runs the exported image path and scores the stored prompt embeddings."""

    def __init__(self, model: Path, queries: Path, threads: int = 2) -> None:
        import onnxruntime as ort

        options = ort.SessionOptions()
        options.intra_op_num_threads = threads
        options.inter_op_num_threads = 1
        self.session: Any = ort.InferenceSession(str(model), options, providers=["CPUExecutionProvider"])
        data = json.loads(queries.read_text(encoding="utf-8"))
        self.prompts: list[str] = data["prompts"]
        self.groups: dict[str, list[int]] = data["groups"]
        self.queries = np.asarray(data["embeddings"], dtype=np.float32)

    def run(self, image: Image) -> RawOutput:
        tensor, side = preprocess(image)
        boxes, embeds, shift, scale, objectness = self.session.run(None, {"pixel_values": tensor})
        logits = (embeds[0] @ self.queries.T + shift[0]) * scale[0]
        return RawOutput(decode_boxes(boxes[0], side), logits.astype(np.float64), objectness[0].astype(np.float64))

    def group_scores(self, raw: RawOutput, group: str) -> Scores:
        """Probability for the best-matching prompt in a group, per patch."""
        return sigmoid(raw.logits[:, self.groups[group]].max(axis=1))
