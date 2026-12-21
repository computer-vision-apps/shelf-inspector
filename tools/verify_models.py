"""Verify the three files in an exported ONNX bundle against its manifest."""

import argparse
import hashlib
import json
import sys
from pathlib import Path

MODELS = Path(__file__).resolve().parents[1] / "models"


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("directory", type=Path, nargs="?", default=MODELS)
    folder = parser.parse_args().directory
    manifest = json.loads((folder / "manifest.json").read_text(encoding="utf-8"))
    entries = {"owlv2-image.onnx": manifest["owlv2"], "dinov2-small.onnx": manifest["dinov2"],
               "owlv2-queries.json": manifest["owlv2"]["queries"]}
    for name, entry in entries.items():
        path = folder / name
        if entry["file"] != name or ("bytes" in entry and path.is_file() and entry["bytes"] != path.stat().st_size):
            print(f"{name}: filename or size does not match the bundle", file=sys.stderr)
            return 1
        if not path.is_file():
            print(f"missing {path.name}: run `python -m tools.export_models` first", file=sys.stderr)
            return 1
        digest = hashlib.sha256()
        with path.open("rb") as handle:
            while chunk := handle.read(1 << 20):
                digest.update(chunk)
        if digest.hexdigest() != entry["sha256"]:
            print(f"{path.name}: SHA-256 does not match the bundle manifest", file=sys.stderr)
            return 1
        print(f"ok {path.name}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
