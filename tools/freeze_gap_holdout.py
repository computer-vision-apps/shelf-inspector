"""Reserve 24 previously unscored SKU-110K photos for local gap labeling."""

from __future__ import annotations

import hashlib
import json
from datetime import date
from pathlib import Path

from backend.evaluation.sku110k import CACHE, draw_subset, frozen_subset, load_boxes
from backend.settings import DATA, ROOT

SEED = 20261203
SIZE = 24
OUTPUT = ROOT / ".local" / "holdout" / "sku110k-gap-v1.json"


def digest(path: Path) -> str:
    with path.open("rb") as handle:
        return hashlib.file_digest(handle, "sha256").hexdigest()


def main() -> None:
    if OUTPUT.exists():
        raise SystemExit("The private gap holdout is already frozen.")
    used = set(frozen_subset("test"))
    candidates = ROOT / ".cache" / "candidates" / "sku110k"
    used.update(path.stem + ".jpg" for path in candidates.glob("*/test_*.npz"))
    eligible = sorted(set(load_boxes("test")) - used)
    chosen = draw_subset(eligible, SIZE, SEED)
    release = json.loads((DATA / "datasets" / "sku110k.json").read_text(encoding="utf-8"))
    manifest = {
        "version": 1, "dataset": "SKU-110K fixed release / publisher test split",
        "dataset_sha256": release["sha256"], "reserved_on": date.today().isoformat(), "seed": SEED,
        "eligibility": "Publisher test names outside the existing frozen product subset and local candidate cache.",
        "rights": "Private academic and noncommercial evaluation only",
        "bay_provenance": "Store and bay IDs unavailable; same-release near-duplicates are possible.",
        "gap_labels": "pending independent labels",
        "photos": [{"filename": name, "sha256": digest(CACHE / "images" / name)} for name in chosen],
    }
    OUTPUT.parent.mkdir(parents=True, exist_ok=True)
    with OUTPUT.open("x", encoding="utf-8", newline="\n") as output:
        output.write(json.dumps(manifest, indent=2) + "\n")
    print(f"Reserved {len(chosen)} photos from {len(eligible)} eligible names. Manifest SHA-256: {digest(OUTPUT)}")


if __name__ == "__main__":
    main()
