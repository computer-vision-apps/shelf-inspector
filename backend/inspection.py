"""Prepare synthetic or authorized image inputs and run local analysis."""
import base64
import json
from dataclasses import dataclass
from hashlib import sha256
from time import perf_counter

import numpy as np

from backend.catalog import DATA, PLANOGRAM, scene_manifest
from backend.contracts import Submission, Upload
from backend.geometry import SIZE, valid_corners
from backend.media import MediaError, asset, decode, preview
from backend.vision import inspect

SAMPLES = {"glare": ("glare-before", "glare-after"), "occlusion": ("test-occluded",)}


@dataclass(frozen=True)
class Frame:
    pixels: np.ndarray
    corners: list
    manifest: dict


def make_frame(data, corners, role, captured_at=None):
    pixels = decode(data)
    height, width = pixels.shape[:2]
    if not valid_corners(corners, width, height):
        raise MediaError("invalid-corners")
    return Frame(pixels, corners, asset(data, pixels, role, captured_at))


def uploaded(upload: Upload, role):
    try:
        data = base64.b64decode(upload.image, validate=True)
    except ValueError as exc:
        raise MediaError("invalid-media") from exc
    timestamp = upload.captured_at.isoformat() if upload.captured_at else None
    return make_frame(data, upload.corners, role, timestamp)


def sample_frame(scene, role):
    data = (DATA / scene["path"]).read_bytes()
    if sha256(data).hexdigest() != scene["sha256"]:
        raise MediaError("invalid-media")
    return make_frame(data, scene["corners"], role)


def prepare(submission: Submission):
    if submission.sample in {"challenge-upper", "challenge-lower"}:
        name = submission.sample.removeprefix("challenge-")
        rows = json.loads((DATA / "challenge-v1.json").read_text(encoding="utf-8"))["scenes"]
        return [sample_frame(next(row for row in rows if row["id"] == name), "before")]
    if submission.sample:
        scenes = {scene["id"]: scene for scene in scene_manifest()["scenes"]}
        return [sample_frame(scenes[scene], role)
                for scene, role in zip(SAMPLES[submission.sample], ("before", "after"))]
    assert submission.before is not None
    frames = [uploaded(submission.before, "before")]
    if submission.after:
        frames.append(uploaded(submission.after, "after"))
    return frames


def analyze_frame(frame, detector):
    start = perf_counter()
    rectified, result = inspect(frame.pixels, frame.corners, detector)
    result["inference_ms"] = round((perf_counter() - start) * 1000, 3)
    role = frame.manifest["role"]
    for finding in result["findings"]:
        finding["facing_id"] = finding["id"]
        finding["id"] = f'{role}-{finding["id"]}'
    metadata = {**frame.manifest, "shelf_region": frame.corners, "rectified_size": SIZE, **result}
    return metadata, {(role, "source"): preview(frame.pixels, frame.corners),
                      (role, "rectified"): preview(rectified)}


def analyze(frames, detector, sample):
    reports, previews = [], {}
    for frame in frames:
        result, images = analyze_frame(frame, detector)
        reports.append(result)
        previews.update(images)
    return {"schema_version": 1, "planogram": PLANOGRAM["id"], "detector": detector,
            "sample": sample, "frames": reports}, previews


def compare(frames):
    if len(frames) < 2:
        return []
    return [{"facing_id": first["facing_id"], "before": effective_label(first), "after": effective_label(second)}
            for first, second in zip(frames[0]["findings"], frames[1]["findings"], strict=True)]


def effective_label(finding):
    return finding["review"]["label"] if finding["review"] else finding["prediction"]


def summarize(findings):
    totals = {"facings": len(findings), "reviewed": 0, "potential_gaps": 0, "unresolved": 0,
              "category_mismatches": 0}
    for finding in findings:
        label = effective_label(finding)
        totals["reviewed"] += int(finding["review"] is not None)
        totals["potential_gaps"] += int(label == "gap")
        totals["unresolved"] += int(label == "unknown")
        totals["category_mismatches"] += int(finding["category_mismatch"])
    return totals
