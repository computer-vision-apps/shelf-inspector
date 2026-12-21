"""Prepare sample or uploaded shelf photos, run the analysis and derive comparisons and totals."""

import base64
import json
from dataclasses import dataclass
from hashlib import sha256
from time import perf_counter

from backend.inspection import planogram as planograms
from backend.inspection.catalog import PLANOGRAM, scene_manifest
from backend.inspection.contracts import Detector, Submission, Upload
from backend.inspection.shelf import SHELF_DETECTOR, ShelfModels, analyze_photo, shelf_previews
from backend.settings import DATA, JsonDict
from backend.vision.facings import FacingDetector, inspect
from backend.vision.geometry import SIZE, Image, Point, valid_corners
from backend.vision.media import MediaError, asset, decode, preview

SAMPLES = {"glare": ("glare-before", "glare-after"), "occlusion": ("test-occluded",)}
# Real shelf photos from Wikimedia Commons (see data/photos/photos.json for authors and licenses).
PHOTO_SAMPLES = {"shelf-vitamins": "nj-jars.jpg", "shelf-chiller": "woking-bare-shelves.jpg",
                 "shelf-household": "tesco-easter-eggs.jpg", "shelf-drinks": "energy-drinks.jpg"}
Previews = dict[tuple[str, str], bytes]


@dataclass(frozen=True)
class Frame:
    pixels: Image
    corners: list[Point]
    manifest: JsonDict


def make_frame(data: bytes, corners: list[Point], role: str, captured_at: str | None = None) -> Frame:
    pixels = decode(data)
    height, width = pixels.shape[:2]
    if not valid_corners(corners, width, height):
        raise MediaError("invalid-corners")
    return Frame(pixels, corners, asset(data, pixels, role, captured_at))


def uploaded(upload: Upload, role: str) -> Frame:
    try:
        data = base64.b64decode(upload.image, validate=True)
    except ValueError as error:
        raise MediaError("invalid-media") from error
    timestamp = upload.captured_at.isoformat() if upload.captured_at else None
    return make_frame(data, list(upload.corners), role, timestamp)


def sample_frame(scene: JsonDict, role: str) -> Frame:
    data = (DATA / scene["path"]).read_bytes()
    if sha256(data).hexdigest() != scene["sha256"]:
        raise MediaError("invalid-media")
    return make_frame(data, scene["corners"], role)


def photo_frame(sample: str) -> Frame:
    photos = {photo["file"]: photo for photo in
              json.loads((DATA / "photos" / "photos.json").read_text(encoding="utf-8"))["photos"]}
    photo = photos[PHOTO_SAMPLES[sample]]
    data = (DATA / "photos" / photo["file"]).read_bytes()
    if sha256(data).hexdigest() != photo["sha256"]:
        raise MediaError("invalid-media")
    pixels = decode(data)
    height, width = pixels.shape[:2]
    corners: list[Point] = [(0, 0), (width - 1, 0), (width - 1, height - 1), (0, height - 1)]
    manifest = asset(data, pixels, "before", None) | {"source": photo["source_page"], "author": photo["author"],
                                                       "license": photo["license"]}
    return Frame(pixels, corners, manifest)


def prepare(submission: Submission) -> list[Frame]:
    if submission.sample in PHOTO_SAMPLES:
        return [photo_frame(submission.sample)]
    if submission.sample in {"challenge-upper", "challenge-lower"}:
        name = submission.sample.removeprefix("challenge-")
        rows = json.loads((DATA / "challenge-v1.json").read_text(encoding="utf-8"))["scenes"]
        return [sample_frame(next(row for row in rows if row["id"] == name), "before")]
    if submission.sample:
        scenes = {scene["id"]: scene for scene in scene_manifest()["scenes"]}
        return [sample_frame(scenes[scene], role)
                for scene, role in zip(SAMPLES[submission.sample], ("before", "after"), strict=False)]
    if submission.before is None:
        raise MediaError("invalid-media")
    frames = [uploaded(submission.before, "before")]
    if submission.after:
        frames.append(uploaded(submission.after, "after"))
    return frames


def analyze_frame(frame: Frame, detector: FacingDetector) -> tuple[JsonDict, Previews]:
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


def analyze_shelf_frame(frame: Frame, models: ShelfModels, plan: planograms.Planogram | None
                        ) -> tuple[JsonDict, Previews]:
    role = frame.manifest["role"]
    result, view = analyze_photo(frame.pixels, frame.corners, role, models, planogram=plan)
    metadata = {**frame.manifest, "shelf_region": frame.corners, **result}
    return metadata, shelf_previews(frame.pixels, frame.corners, view, role)


def analyze(frames: list[Frame], detector: Detector, sample: str | None, *,
            models: ShelfModels | None = None, planogram: str = "none") -> tuple[JsonDict, Previews]:
    reports, previews = [], {}
    plan = planograms.load(planogram) if detector == SHELF_DETECTOR and planogram != "none" else None
    for frame in frames:
        if detector == SHELF_DETECTOR:
            if models is None:
                raise MediaError("models-missing")
            result, images = analyze_shelf_frame(frame, models, plan)
        else:
            facing: FacingDetector = "brightness-v1" if detector == "brightness-v1" else "appearance-v1"
            result, images = analyze_frame(frame, facing)
        reports.append(result)
        previews.update(images)
    used = PLANOGRAM["id"] if detector != SHELF_DETECTOR else (plan.id if plan else None)
    return {"schema_version": 2, "planogram": used, "detector": detector,
            "sample": sample, "frames": reports}, previews


def compare(frames: list[JsonDict]) -> list[JsonDict]:
    """Facing-by-facing labels for the fixed three-facing shelf. Free-form photos compare totals instead."""
    if len(frames) < 2 or any(finding.get("kind", "facing") != "facing" for frame in frames
                              for finding in frame["findings"]):
        return []
    return [{"facing_id": first["facing_id"], "before": effective_label(first), "after": effective_label(second)}
            for first, second in zip(frames[0]["findings"], frames[1]["findings"], strict=True)]


def effective_label(finding: JsonDict) -> str:
    label: str = finding["review"]["label"] if finding["review"] else finding["prediction"]
    return label


def summarize(findings: list[JsonDict]) -> dict[str, int]:
    totals = {"facings": len(findings), "reviewed": 0, "potential_gaps": 0, "unresolved": 0,
              "category_mismatches": 0, "possibly_misplaced": 0}
    for finding in findings:
        label = effective_label(finding)
        totals["reviewed"] += int(finding["review"] is not None)
        totals["potential_gaps"] += int(label == "gap")
        totals["unresolved"] += int(label == "unknown")
        totals["category_mismatches"] += int(finding["category_mismatch"])
        totals["possibly_misplaced"] += int(finding.get("kind") == "misplaced" and label == "occupied"
                                            and not (finding["review"] and finding["review"]["observed_category"]
                                                     == finding["category"]))
    return totals
