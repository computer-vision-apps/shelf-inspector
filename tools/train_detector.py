"""Fine-tune RT-DETR-R18 to find product facings on SKU-110K, then export it to ONNX and check the export.

    # On a free Kaggle or Colab GPU (see notebooks/train_rtdetr_sku110k.ipynb):
    python -m tools.train_detector --data /kaggle/working/sku110k --epochs 12 --batch 8 --out models
    # On any computer: a two-step CPU run of the whole path (data, loss, save, export, check). It trains nothing.
    python -m tools.train_detector --smoke

Training uses 640 x 640 crops so a crop never holds more products than the model's 300 queries. Images are first
scaled so their longer side is 1,600 px, which keeps products at a size similar to inference with 3 x 3 tiles.
Weights start from `PekingU/rtdetr_r18vd_coco_o365` (Apache-2.0) at a pinned revision. No Ultralytics code is used.
"""

from __future__ import annotations

import argparse
import hashlib
import json
import random
import sys
import time
from datetime import UTC, datetime
from pathlib import Path
from typing import Any

import cv2
import numpy as np
import onnxruntime as ort
import torch
from torch import nn
from transformers import RTDetrForObjectDetection

from backend.evaluation.sku110k import CACHE, frozen_subset, load_boxes
from backend.settings import ROOT

BASE, REVISION = "PekingU/rtdetr_r18vd_coco_o365", "386c43855d01bcd966e548f3296fbd2cd2a2a40b"
TILE = 640
LONG_SIDE = 1600
MAX_OBJECTS = 300


def crop_sample(image: np.ndarray[Any, Any], boxes: np.ndarray[Any, Any], rng: random.Random
                ) -> tuple[np.ndarray[Any, Any], np.ndarray[Any, Any]]:
    """A random 640 x 640 window and the boxes that keep at least half their area inside it (pixels)."""
    scale = LONG_SIDE / max(image.shape[:2])
    image = cv2.resize(image, None, fx=scale, fy=scale, interpolation=cv2.INTER_AREA)
    boxes = boxes * scale
    height, width = image.shape[:2]
    canvas = np.full((max(height, TILE), max(width, TILE), 3), 114, np.uint8)
    canvas[:height, :width] = image
    x0 = rng.randint(0, canvas.shape[1] - TILE)
    y0 = rng.randint(0, canvas.shape[0] - TILE)
    window = canvas[y0:y0 + TILE, x0:x0 + TILE]
    shifted = boxes - np.array([x0, y0, x0, y0])
    clipped = np.clip(shifted, 0, TILE)
    area = (shifted[:, 2] - shifted[:, 0]) * (shifted[:, 3] - shifted[:, 1])
    kept_area = (clipped[:, 2] - clipped[:, 0]) * (clipped[:, 3] - clipped[:, 1])
    keep = kept_area >= 0.5 * np.maximum(area, 1)
    return window, clipped[keep][:MAX_OBJECTS]


class TileDataset(torch.utils.data.Dataset[tuple[torch.Tensor, dict[str, torch.Tensor]]]):
    def __init__(self, folder: Path, split: str, names: list[str] | None, *, crops_per_image: int, seed: int) -> None:
        self.folder = folder
        self.truth = load_boxes(split, folder)
        self.names = names or sorted(self.truth)
        self.crops_per_image = crops_per_image
        self.rng = random.Random(seed)  # noqa: S311 - data augmentation, not security

    def __len__(self) -> int:
        return len(self.names) * self.crops_per_image

    def __getitem__(self, index: int) -> tuple[torch.Tensor, dict[str, torch.Tensor]]:
        name = self.names[index // self.crops_per_image]
        image = cv2.imread(str(self.folder / "images" / name), cv2.IMREAD_COLOR)
        if image is None:
            raise OSError(f"cannot read {name}")
        window, boxes = crop_sample(np.asarray(image), self.truth[name], self.rng)
        rgb = cv2.cvtColor(window, cv2.COLOR_BGR2RGB).astype(np.float32) / 255.0  # RT-DETR uses [0, 1] input
        centre = (boxes[:, :2] + boxes[:, 2:]) / 2 / TILE
        size = (boxes[:, 2:] - boxes[:, :2]) / TILE
        target = {"class_labels": torch.zeros(len(boxes), dtype=torch.long),
                  "boxes": torch.from_numpy(np.concatenate([centre, size], axis=1).astype(np.float32))}
        return torch.from_numpy(rgb.transpose(2, 0, 1).copy()), target


def collate(batch: list[tuple[torch.Tensor, dict[str, torch.Tensor]]]
            ) -> tuple[torch.Tensor, list[dict[str, torch.Tensor]]]:
    return torch.stack([pixels for pixels, _ in batch]), [target for _, target in batch]


class Exported(nn.Module):
    def __init__(self, model: RTDetrForObjectDetection) -> None:
        super().__init__()
        self.model = model

    def forward(self, pixel_values: torch.Tensor) -> tuple[torch.Tensor, torch.Tensor]:
        output = self.model(pixel_values=pixel_values)
        return output.logits, output.pred_boxes


def train(model: RTDetrForObjectDetection, loader: torch.utils.data.DataLoader[Any], epochs: int, *, device: str,
          max_steps: int | None) -> list[float]:
    optimizer = torch.optim.AdamW(model.parameters(), lr=1e-4, weight_decay=1e-4)
    use_amp = device == "cuda"
    scaler = torch.amp.GradScaler(enabled=use_amp)
    losses, step = [], 0
    model.train()
    for epoch in range(epochs):
        for pixels, targets in loader:
            moved = [{key: value.to(device) for key, value in target.items()} for target in targets]
            with torch.autocast(device_type=device, enabled=use_amp):
                loss = model(pixel_values=pixels.to(device), labels=moved).loss
            optimizer.zero_grad()
            scaler.scale(loss).backward()
            scaler.unscale_(optimizer)
            torch.nn.utils.clip_grad_norm_(model.parameters(), 0.1)
            scaler.step(optimizer)
            scaler.update()
            losses.append(float(loss))
            step += 1
            if step % 50 == 0 or max_steps:
                print(f"epoch {epoch + 1} step {step} loss {np.mean(losses[-50:]):.3f}", flush=True)
            if max_steps and step >= max_steps:
                return losses
    return losses


def export(model: RTDetrForObjectDetection, sample: torch.Tensor, path: Path) -> dict[str, float]:
    """Writes the ONNX file and returns the largest absolute difference from PyTorch on a fixed tile."""
    wrapper = Exported(model.eval().to("cpu")).eval()
    with torch.no_grad():
        torch.onnx.export(wrapper, (sample,), str(path), input_names=["pixel_values"],
                          output_names=["logits", "pred_boxes"], opset_version=18, dynamo=True, external_data=False)
        expected = [tensor.numpy() for tensor in wrapper(sample)]
    actual = ort.InferenceSession(str(path), providers=["CPUExecutionProvider"]).run(None, {"pixel_values":
                                                                                             sample.numpy()})
    return {name: float(np.abs(want - got).max())
            for name, want, got in zip(("logits", "pred_boxes"), expected, actual, strict=True)}


def sha256(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


def main() -> None:
    # PyTorch's exporter prints emoji; a Windows console may not be UTF-8 by default.
    sys.stdout.reconfigure(encoding="utf-8", errors="replace")  # type: ignore[union-attr]
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--data", type=Path, default=CACHE, help="folder with images/ and annotations/")
    parser.add_argument("--epochs", type=int, default=12)
    parser.add_argument("--batch", type=int, default=8)
    parser.add_argument("--crops", type=int, default=4, help="random crops per training image per epoch")
    parser.add_argument("--out", type=Path, default=ROOT / "models")
    parser.add_argument("--smoke", action="store_true", help="two CPU steps on 4 validation images; trains nothing")
    args = parser.parse_args()
    torch.manual_seed(0)
    device = "cuda" if torch.cuda.is_available() and not args.smoke else "cpu"
    split, names = ("val", frozen_subset("val")[:4]) if args.smoke else ("train", None)
    out = ROOT / ".tmp" / "smoke" if args.smoke else args.out
    out.mkdir(parents=True, exist_ok=True)
    dataset = TileDataset(args.data, split, names, crops_per_image=1 if args.smoke else args.crops, seed=0)
    loader = torch.utils.data.DataLoader(dataset, batch_size=2 if args.smoke else args.batch, shuffle=True,
                                         collate_fn=collate, num_workers=0 if args.smoke else 4)
    model = RTDetrForObjectDetection.from_pretrained(BASE, revision=REVISION, num_labels=1,
                                                     id2label={0: "product"}, label2id={"product": 0},
                                                     ignore_mismatched_sizes=True)
    model.to(device)  # type: ignore[arg-type]  # transformers annotates .to() through a decorator
    start = time.perf_counter()
    losses = train(model, loader, 1 if args.smoke else args.epochs, device=device, max_steps=2 if args.smoke else None)
    model.save_pretrained(out / "rtdetr-r18-sku110k")
    path = out / "rtdetr-r18-sku110k.onnx"
    differences = export(model, dataset[0][0][None], path)
    record = {"base": BASE, "revision": REVISION, "license": "Apache-2.0", "file": path.name,
              "sha256": sha256(path), "bytes": path.stat().st_size, "input": [1, 3, TILE, TILE],
              "trained_on": "smoke test only (2 steps, 4 validation images)" if args.smoke else "SKU-110K train",
              "epochs": 0 if args.smoke else args.epochs, "steps": len(losses),
              "final_loss": round(float(np.mean(losses[-50:])), 4), "device": device,
              "minutes": round((time.perf_counter() - start) / 60, 1),
              "max_abs_difference_vs_pytorch": differences, "date": datetime.now(UTC).date().isoformat()}
    (out / "rtdetr-r18-sku110k.json").write_text(json.dumps(record, indent=2) + "\n", encoding="utf-8")
    print(json.dumps(record, indent=2))


if __name__ == "__main__":
    main()
