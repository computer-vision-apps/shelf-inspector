"""Immutable synthetic assets and the versioned facing layout."""
import json
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
DATA = ROOT / "data"
PLANOGRAM = json.loads((DATA / "planogram-v1.json").read_text(encoding="utf-8"))


def scene_manifest():
    return json.loads((DATA / "scenes-v1.json").read_text(encoding="utf-8"))


def box_points(box):
    left, top, right, bottom = box
    return [(left, top), (right, top), (right, bottom), (left, bottom)]
