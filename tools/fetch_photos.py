"""Download the licensed Wikimedia Commons shelf photos listed in data/photos/photos.json and verify them.

    python -m tools.fetch_photos            # download any missing photo and check every SHA-256
    python -m tools.fetch_photos --record   # first download: fill in author, license and SHA-256 from Commons

Each photo is a Commons-rendered JPEG near 1,600 px on its long side (Commons snaps to its standard sizes).
Licenses are CC0, CC BY or CC BY-SA; the attribution for each file is in data/photos/photos.json and
docs/dataset-register.md. Commons rate-limits bulk
downloads, so the script pauses between requests and, on HTTP 429, waits for the Retry-After time (at most 15
minutes) before trying once more.
"""

from __future__ import annotations

import argparse
import hashlib
import html
import json
import re
import time
import urllib.error
import urllib.parse
import urllib.request
from pathlib import Path
from typing import Any

ROOT = Path(__file__).resolve().parents[1]
PHOTOS = ROOT / "data" / "photos"
MANIFEST = PHOTOS / "photos.json"
API = "https://commons.wikimedia.org/w/api.php"
AGENT = "ShelfInspectorPhotoFetcher/0.2 (local evaluation script)"
LONG_SIDE = 1600
ALLOWED = {"CC0", "CC BY 2.0", "CC BY 3.0", "CC BY 4.0", "CC BY-SA 2.0", "CC BY-SA 3.0", "CC BY-SA 4.0"}


def fetch(url: str) -> bytes:
    for attempt in range(2):
        request = urllib.request.Request(url, headers={"User-Agent": AGENT})  # noqa: S310 - fixed https hosts
        try:
            with urllib.request.urlopen(request, timeout=60) as response:  # noqa: S310 - fixed https hosts
                data: bytes = response.read(16 * 1024 * 1024)
                time.sleep(4)
                return data
        except urllib.error.HTTPError as error:
            if error.code != 429 or attempt:
                raise
            wait = min(900, int(error.headers.get("Retry-After", "600")))
            print(f"Commons asked us to wait {wait} s")
            time.sleep(wait)
    raise SystemExit("unreachable")


def plain(text: str) -> str:
    return html.unescape(re.sub(r"<[^>]+>", "", text)).strip()


def describe(title: str) -> dict[str, Any]:
    query = urllib.parse.urlencode({"action": "query", "titles": title, "prop": "imageinfo", "format": "json",
                                    "formatversion": "2", "iiprop": "url|size|extmetadata"})
    page = json.loads(fetch(f"{API}?{query}"))["query"]["pages"][0]
    info = page["imageinfo"][0]
    meta = info["extmetadata"]
    width, height = info["width"], info["height"]
    target_width = LONG_SIDE if width >= height else round(LONG_SIDE * width / height)
    license_name = meta["LicenseShortName"]["value"]
    if license_name not in ALLOWED:
        raise SystemExit(f"{title}: license {license_name} is not on the allow-list")
    return {"source_page": info["descriptionurl"], "author": plain(meta.get("Artist", {}).get("value", "unknown")),
            "license": license_name, "license_url": meta.get("LicenseUrl", {}).get("value"),
            "original_size": [width, height], "target_width": min(target_width, width)}


def thumbnail_url(title: str, width: int) -> str:
    query = urllib.parse.urlencode({"action": "query", "titles": title, "prop": "imageinfo", "format": "json",
                                    "formatversion": "2", "iiprop": "url", "iiurlwidth": width})
    info = json.loads(fetch(f"{API}?{query}"))["query"]["pages"][0]["imageinfo"][0]
    url: str = info.get("thumburl") or info["url"]
    return url


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--record", action="store_true", help="fill in metadata and hashes for new entries")
    args = parser.parse_args()
    manifest = json.loads(MANIFEST.read_text(encoding="utf-8"))
    for entry in manifest["photos"]:
        path = PHOTOS / entry["file"]
        if args.record and "sha256" not in entry:
            entry.update(describe(entry["title"]))
        if not path.exists():
            path.write_bytes(fetch(thumbnail_url(entry["title"], entry["target_width"])))
        digest = hashlib.sha256(path.read_bytes()).hexdigest()
        if args.record and "sha256" not in entry:
            entry["sha256"] = digest
            MANIFEST.write_text(json.dumps(manifest, indent=2, ensure_ascii=False) + "\n", encoding="utf-8",
                                newline="\n")
        elif digest != entry["sha256"]:
            raise SystemExit(f"{entry['file']}: SHA-256 mismatch")
        print(f"ok {entry['file']} {entry['license']}")


if __name__ == "__main__":
    main()
