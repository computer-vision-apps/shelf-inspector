"""Export the two pretrained models to ONNX and check them against PyTorch.

    python -m tools.export_models            # OWLv2 image path, prompt embeddings and DINOv2-small
    python -m tools.export_models --queries  # only re-encode the prompts (after editing PROMPTS)

Needs the model-export packages: pip install --require-hashes -r backend/requirements-models.lock.txt
Weights are downloaded from Hugging Face at pinned revisions (both Apache-2.0) into the local Hugging Face cache.
Use --output-dir to stage the ONNX files, query vectors, and their verification manifest together.
"""

from __future__ import annotations

import argparse
import hashlib
import json
import platform
import sys
from datetime import UTC, datetime
from pathlib import Path
from tempfile import TemporaryDirectory
from typing import Any

import cv2
import numpy as np
import onnxruntime as ort
import torch
from huggingface_hub import hf_hub_download
from torch import nn
from transformers import AutoModel, AutoTokenizer, Owlv2ForObjectDetection

from backend.settings import DATA, ROOT
from backend.vision import embedding, owlv2

MODELS = ROOT / "models"
OWL_REPO, OWL_REVISION = "google/owlv2-base-patch16-ensemble", "cfd3195ba4ea9592eec887ded089f4c08eff231d"
DINO_REPO, DINO_REVISION = "facebook/dinov2-small", "ed25f3a31f01632728cabb09d1542f84ab7b0056"
OWL_WEIGHTS = "e1e130b9e404cf91a75ad45644c1da9d7fa5284085eecc864266a6923efb99e7"
DINO_WEIGHTS = "ae1e99fcefd534ed978cdeb8326f08030c96e28b7a81ffcbc98a857c84d14be1"
# Prompt groups. "product" finds facings; "empty" finds bare shelf. Tuned on the SKU-110K validation split only.
PROMPTS = {
    "product": ["a product on a store shelf", "a box", "a bottle", "a can", "a packaged product"],
    "empty": ["an empty shelf", "empty space on a store shelf"],
}
GOLDEN = DATA / "fixtures" / "glare-before.png"


class OwlImagePath(nn.Module):
    """The image half of Owlv2ForObjectDetection: everything that does not depend on the text prompts."""

    def __init__(self, model: Owlv2ForObjectDetection) -> None:
        super().__init__()
        self.model = model

    def forward(self, pixel_values: torch.Tensor) -> tuple[torch.Tensor, ...]:
        feature_map = self.model.image_embedder(pixel_values=pixel_values)[0]
        batch, rows, cols, width = feature_map.shape
        features = feature_map.reshape(batch, rows * cols, width)
        boxes = self.model.box_predictor(features, feature_map)
        head = self.model.class_head
        embeds = head.dense0(features)
        embeds = embeds / (torch.linalg.norm(embeds, dim=-1, keepdim=True) + 1e-6)
        shift = head.logit_shift(features)
        scale = head.elu(head.logit_scale(features)) + 1
        objectness = self.model.objectness_predictor(features)
        return boxes, embeds, shift, scale, objectness


class DinoCls(nn.Module):
    def __init__(self, model: nn.Module) -> None:
        super().__init__()
        self.model = model

    def forward(self, pixel_values: torch.Tensor) -> torch.Tensor:
        output: torch.Tensor = self.model(pixel_values=pixel_values).pooler_output
        return output


def sha256(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as handle:
        while chunk := handle.read(1 << 20):
            digest.update(chunk)
    return digest.hexdigest()


def check_weights(repo: str, revision: str, expected: str) -> None:
    path = Path(hf_hub_download(repo, "model.safetensors", revision=revision, token=False))
    if sha256(path) != expected:
        raise SystemExit(f"{repo}: upstream Safetensors SHA-256 mismatch")


def load_owl() -> Owlv2ForObjectDetection:
    check_weights(OWL_REPO, OWL_REVISION, OWL_WEIGHTS)
    model: Owlv2ForObjectDetection = Owlv2ForObjectDetection.from_pretrained(
        OWL_REPO, revision=OWL_REVISION, use_safetensors=True, token=False).eval()
    return model


def golden_image() -> np.ndarray[Any, Any]:
    image = cv2.imread(str(GOLDEN), cv2.IMREAD_COLOR)
    if image is None:
        raise SystemExit(f"cannot read {GOLDEN}")
    return image


def encode_queries(model: Owlv2ForObjectDetection) -> dict[str, Any]:
    tokenizer = AutoTokenizer.from_pretrained(OWL_REPO, revision=OWL_REVISION, token=False)
    prompts = [prompt for group in PROMPTS.values() for prompt in group]
    tokens = tokenizer(prompts, padding="max_length", max_length=16, return_tensors="pt")
    with torch.no_grad():
        text = model.owlv2.get_text_features(input_ids=tokens["input_ids"], attention_mask=tokens["attention_mask"])
    text = getattr(text, "pooler_output", text)
    text = text / (torch.linalg.norm(text, dim=-1, keepdim=True) + 1e-6)
    groups, index = {}, 0
    for name, group in PROMPTS.items():
        groups[name] = list(range(index, index + len(group)))
        index += len(group)
    embeddings = [[round(float(value), 7) for value in row] for row in text.numpy()]
    return {"model": OWL_REPO, "revision": OWL_REVISION, "prompts": prompts, "groups": groups,
            "embeddings": embeddings, "tokens": tokens}


def check_owl_wrapper(model: Owlv2ForObjectDetection, wrapper: OwlImagePath, queries: dict[str, Any],
                      tensor: torch.Tensor) -> float:
    """Our wrapper plus stored prompt embeddings must reproduce the full model's logits."""
    tokens = queries["tokens"]
    with torch.no_grad():
        official = model(input_ids=tokens["input_ids"], attention_mask=tokens["attention_mask"],
                          pixel_values=tensor).logits[0].numpy()
        _, embeds, shift, scale, _ = wrapper(tensor)
    stored = np.asarray(queries["embeddings"], dtype=np.float32)
    ours = (embeds[0].numpy() @ stored.T + shift[0].numpy()) * scale[0].numpy()
    return float(np.abs(official - ours).max())


def export_owl(record: dict[str, Any], output: Path) -> None:
    model = load_owl()
    wrapper = OwlImagePath(model).eval()
    queries = encode_queries(model)
    tensor_np, _ = owlv2.preprocess(golden_image())
    tensor = torch.from_numpy(tensor_np)
    wrapper_error = check_owl_wrapper(model, wrapper, queries, tensor)
    queries_path = output / "owlv2-queries.json"
    public = {key: value for key, value in queries.items() if key != "tokens"}
    queries_path.write_text(json.dumps(public) + "\n", encoding="utf-8", newline="\n")
    path = output / "owlv2-image.onnx"
    names = ["pred_boxes", "class_embeds", "logit_shift", "logit_scale", "objectness_logits"]
    with torch.no_grad():
        torch.onnx.export(wrapper, (tensor,), str(path), input_names=["pixel_values"], output_names=names,
                          opset_version=18, dynamo=True, external_data=False)
        expected = [output.numpy() for output in wrapper(tensor)]
    session = ort.InferenceSession(str(path), providers=["CPUExecutionProvider"])
    actual = session.run(None, {"pixel_values": tensor_np})
    differences = {name: float(np.abs(want - got).max()) for name, want, got in zip(names, expected, actual,
                                                                                     strict=True)}
    if not (max(differences.values()) <= 0.01 and wrapper_error <= 0.0001):
        raise SystemExit(f"OWLv2 export did not match PyTorch: {differences}, wrapper logits {wrapper_error}")
    record["owlv2"] = {"repo": OWL_REPO, "revision": OWL_REVISION, "license": "Apache-2.0", "file": path.name,
                       "sha256": sha256(path), "bytes": path.stat().st_size, "input": [1, 3, 960, 960],
                       "outputs": names, "golden_input": GOLDEN.relative_to(ROOT).as_posix(),
                       "max_abs_difference_vs_pytorch": differences,
                       "wrapper_logit_difference_vs_transformers": wrapper_error,
                       "queries": {"file": queries_path.name, "sha256": sha256(queries_path), "prompts": PROMPTS}}


def export_dino(record: dict[str, Any], output: Path) -> None:
    check_weights(DINO_REPO, DINO_REVISION, DINO_WEIGHTS)
    model = AutoModel.from_pretrained(DINO_REPO, revision=DINO_REVISION, use_safetensors=True, token=False).eval()
    wrapper = DinoCls(model).eval()
    image = golden_image()
    crops = [image[60:300, 100:260], image[40:200, 400:700]]
    batch_np = np.stack([embedding.prepare_crop(crop) for crop in crops]).astype(np.float32)
    batch = torch.from_numpy(batch_np)
    path = output / "dinov2-small.onnx"
    dims = {"pixel_values": {0: torch.export.Dim("batch", min=1, max=64)}}
    with torch.no_grad():
        torch.onnx.export(wrapper, (batch,), str(path), input_names=["pixel_values"], output_names=["embedding"],
                          opset_version=18, dynamo=True, external_data=False, dynamic_shapes=dims)
        expected = wrapper(batch).numpy()
    session = ort.InferenceSession(str(path), providers=["CPUExecutionProvider"])
    actual = session.run(None, {"pixel_values": batch_np})[0]
    difference = float(np.abs(expected - actual).max())
    if not difference <= 0.001:
        raise SystemExit(f"DINOv2 export did not match PyTorch: {difference}")
    record["dinov2"] = {"repo": DINO_REPO, "revision": DINO_REVISION, "license": "Apache-2.0", "file": path.name,
                        "sha256": sha256(path), "bytes": path.stat().st_size, "input": ["batch", 3, 224, 224],
                        "outputs": ["embedding"],
                        "max_abs_difference_vs_pytorch": difference,
                        "golden_cosine_similarity": float(np.dot(*embedding.normalize(actual)))}


def write_bundle(output: Path, *, queries_only: bool) -> dict[str, Any]:
    manifest_path = output / "manifest.json"
    record: dict[str, Any] = json.loads(manifest_path.read_text(encoding="utf-8")) if manifest_path.exists() else {}
    torch.manual_seed(0)
    if queries_only:
        model = load_owl()
        queries = encode_queries(model)
        path = output / "owlv2-queries.json"
        path.write_text(json.dumps({k: v for k, v in queries.items() if k != "tokens"}) + "\n", encoding="utf-8")
        record["owlv2"]["queries"] = {"file": path.name, "sha256": sha256(path), "prompts": PROMPTS}
    else:
        export_owl(record, output)
        export_dino(record, output)
    record["exported_with"] = {"torch": torch.__version__, "onnxruntime": ort.__version__,
                               "python": platform.python_version(), "date": datetime.now(UTC).date().isoformat()}
    manifest_path.write_text(json.dumps(record, indent=2) + "\n", encoding="utf-8", newline="\n")
    return record


def main() -> None:
    # PyTorch's exporter prints emoji; a Windows console may not be UTF-8 by default.
    sys.stdout.reconfigure(encoding="utf-8", errors="replace")  # type: ignore[union-attr]
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--queries", action="store_true", help="only re-encode the OWLv2 prompts in an existing bundle")
    parser.add_argument("--output-dir", type=Path, help="write a new verified ONNX bundle here")
    args = parser.parse_args()
    output: Path = args.output_dir or MODELS
    if args.output_dir is None or args.queries:
        output.mkdir(parents=True, exist_ok=True)
        record = write_bundle(output, queries_only=args.queries)
    else:
        if output.exists():
            parser.error("--output-dir already exists; choose a new directory for the exported bundle")
        output.parent.mkdir(parents=True, exist_ok=True)
        with TemporaryDirectory(prefix=".shelf-export-", dir=output.parent) as scratch:
            bundle = Path(scratch) / "bundle"
            bundle.mkdir()
            record = write_bundle(bundle, queries_only=False)
            bundle.rename(output)
    print(json.dumps(record, indent=2))


if __name__ == "__main__":
    main()
