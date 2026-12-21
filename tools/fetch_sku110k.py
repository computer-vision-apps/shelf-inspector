"""Download SKU-110K into .cache/datasets/sku110k, verify it and unpack the parts you need.

SKU-110K is for academic, non-commercial use by the person who downloads it. This script keeps the archive and the
images in the git-ignored cache. Never commit them, put them in the container image, or show them in the docs.

    python -m tools.fetch_sku110k                 # download (resumable), verify, unpack test + val
    python -m tools.fetch_sku110k --splits train  # also unpack the training images

The publisher lists no checksum. The first complete download records its SHA-256 in data/datasets/sku110k.json
(with --record-hash); every later download must match it.
"""

from __future__ import annotations

import argparse
import hashlib
import json
import re
import sys
import tarfile
import time
import urllib.request
from concurrent.futures import ThreadPoolExecutor
from datetime import UTC, datetime
from pathlib import Path
from typing import Any

ROOT = Path(__file__).resolve().parents[1]
MANIFEST = ROOT / "data" / "datasets" / "sku110k.json"
CACHE = ROOT / ".cache" / "datasets" / "sku110k"
CHUNK = 64 * 1024 * 1024
READ = 1024 * 1024
MEMBER = re.compile(
    r"SKU110K_fixed/(?:images/(?P<split>train|val|test)_\d{1,5}\.jpg"
    r"|annotations/annotations_(?:train|val|test)\.csv)",
)
MAX_MEMBER_BYTES = 64 * 1024 * 1024


def load_manifest() -> dict[str, Any]:
    manifest: dict[str, Any] = json.loads(MANIFEST.read_text(encoding="utf-8"))
    return manifest


def fetch_part(url: str, index: int, total: int, parts: Path) -> int:
    start = index * CHUNK
    end = min(total, start + CHUNK) - 1
    expected = end - start + 1
    target = parts / f"{index:05d}.part"
    if target.exists() and target.stat().st_size == expected:
        return expected
    for attempt in range(6):
        try:
            request = urllib.request.Request(url, headers={"Range": f"bytes={start}-{end}"})  # noqa: S310 - fixed https URL
            with urllib.request.urlopen(request, timeout=60) as response:  # noqa: S310
                if response.status != 206:
                    raise OSError(f"expected 206, got {response.status}")
                temporary = target.with_suffix(".tmp")
                received = 0
                with temporary.open("wb") as out:
                    while chunk := response.read(READ):
                        received += len(chunk)
                        if received > expected:
                            raise OSError("server sent more bytes than requested")
                        out.write(chunk)
            if received != expected:
                raise OSError(f"short part {index}: {received} of {expected} bytes")
            temporary.replace(target)
            return expected
        except OSError as error:
            wait = min(60, 2**attempt)
            print(f"part {index}: {error}; retrying in {wait}s", file=sys.stderr)
            time.sleep(wait)
    raise SystemExit(f"part {index} failed after 6 attempts")


def download(manifest: dict[str, Any], workers: int) -> Path:
    archive = CACHE / "SKU110K_fixed.tar.gz"
    if archive.exists() and archive.stat().st_size == manifest["bytes"]:
        return archive
    parts = CACHE / "parts"
    parts.mkdir(parents=True, exist_ok=True)
    total = manifest["bytes"]
    count = (total + CHUNK - 1) // CHUNK
    done = 0
    with ThreadPoolExecutor(max_workers=workers) as pool:
        for received in pool.map(lambda i: fetch_part(manifest["url"], i, total, parts), range(count)):
            done += received
            print(f"\r{done / total:6.1%} of {total / 1e9:.1f} GB", end="", flush=True)
    print()
    temporary = archive.with_suffix(".tmp")
    with temporary.open("wb") as out:
        for index in range(count):
            out.write((parts / f"{index:05d}.part").read_bytes())
    if temporary.stat().st_size != total:
        raise SystemExit("assembled archive has the wrong size")
    temporary.replace(archive)
    for part in parts.glob("*.part"):
        part.unlink()
    parts.rmdir()
    return archive


def sha256_of(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as handle:
        while chunk := handle.read(READ * 8):
            digest.update(chunk)
    return digest.hexdigest()


def verify(archive: Path, manifest: dict[str, Any], record: bool) -> str:
    print("Checking SHA-256 ...")
    actual = sha256_of(archive)
    if manifest["sha256"] is None:
        if not record:
            raise SystemExit(f"No pinned hash yet. Got {actual}. Re-run with --record-hash to pin it.")
        manifest["sha256"] = actual
        MANIFEST.write_text(json.dumps(manifest, indent=2) + "\n", encoding="utf-8", newline="\n")
        print(f"Pinned {actual}")
    elif actual != manifest["sha256"]:
        raise SystemExit(f"SHA-256 mismatch: expected {manifest['sha256']}, got {actual}")
    return actual


def unpack(archive: Path, splits: set[str]) -> dict[str, int]:
    counts: dict[str, int] = {"images": 0, "annotations": 0, "skipped": 0}
    images = CACHE / "images"
    images.mkdir(parents=True, exist_ok=True)
    annotations = CACHE / "annotations"
    annotations.mkdir(parents=True, exist_ok=True)
    with tarfile.open(archive, "r|gz") as stream:
        for member in stream:
            match = MEMBER.fullmatch(member.name)
            if not member.isfile() or match is None or member.size > MAX_MEMBER_BYTES:
                counts["skipped"] += 1
                continue
            split = match.group("split")
            if split is not None and split not in splits:
                continue
            folder = images if split else annotations
            target = folder / Path(member.name).name
            if target.exists() and target.stat().st_size == member.size:
                counts["images" if split else "annotations"] += 1
                continue
            source = stream.extractfile(member)
            if source is None:
                counts["skipped"] += 1
                continue
            temporary = target.with_suffix(".tmp")
            temporary.write_bytes(source.read(MAX_MEMBER_BYTES + 1))
            temporary.replace(target)
            counts["images" if split else "annotations"] += 1
    return counts


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--splits", default="test,val", help="comma-separated image splits to unpack")
    parser.add_argument("--workers", type=int, default=6)
    parser.add_argument("--record-hash", action="store_true", help="pin the SHA-256 on the first download")
    args = parser.parse_args()
    splits = {name for name in args.splits.split(",") if name}
    if not splits <= {"train", "val", "test"} or not 1 <= args.workers <= 8:
        parser.error("splits must be train, val or test and workers 1-8")
    manifest = load_manifest()
    archive = download(manifest, args.workers)
    digest = verify(archive, manifest, args.record_hash)
    counts = unpack(archive, splits)
    stamp = {"sha256": digest, "splits": sorted(splits), "counts": counts,
             "verified_at": datetime.now(UTC).isoformat(timespec="seconds")}
    (CACHE / "VERIFIED.json").write_text(json.dumps(stamp, indent=2) + "\n", encoding="utf-8")
    print(json.dumps(stamp, indent=2))


if __name__ == "__main__":
    main()
