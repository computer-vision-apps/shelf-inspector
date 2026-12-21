"""Versioned sample shelves and the fixture planogram."""

import json

from backend.settings import DATA, JsonDict
from backend.vision.facings import LAYOUT

PLANOGRAM = LAYOUT


def scene_manifest() -> JsonDict:
    manifest: JsonDict = json.loads((DATA / "scenes-v1.json").read_text(encoding="utf-8"))
    return manifest
