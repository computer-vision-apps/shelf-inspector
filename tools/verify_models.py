"""Check that the ONNX files in models/ match models/manifest.json (run while building the container image).

    python tools/verify_models.py

Exits with status 1 and names the file if a model is missing or its SHA-256 differs from the manifest.
"""

import hashlib
import json
import sys
from pathlib import Path

MODELS = Path(__file__).resolve().parents[1] / "models"


def main() -> int:
    manifest = json.loads((MODELS / "manifest.json").read_text(encoding="utf-8"))
    entries = [manifest["owlv2"], manifest["dinov2"], manifest["owlv2"]["queries"]]
    for entry in entries:
        path = MODELS / entry["file"]
        if not path.is_file():
            print(f"missing {path.name}: run `python -m tools.export_models` first", file=sys.stderr)
            return 1
        digest = hashlib.sha256()
        with path.open("rb") as handle:
            while chunk := handle.read(1 << 20):
                digest.update(chunk)
        if digest.hexdigest() != entry["sha256"]:
            print(f"{path.name}: SHA-256 does not match models/manifest.json", file=sys.stderr)
            return 1
        print(f"ok {path.name}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
