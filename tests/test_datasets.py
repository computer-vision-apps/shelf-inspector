"""The committed photos, annotations and frozen subsets are consistent with their manifests."""

import hashlib
import json

import cv2
import pytest

from backend.evaluation.sku110k import SEED, SIZES, SUBSETS, draw_subset
from backend.settings import DATA

PHOTOS = json.loads((DATA / "photos" / "photos.json").read_text(encoding="utf-8"))
GAPS = json.loads((DATA / "annotations" / "commons-gaps-v1.json").read_text(encoding="utf-8"))
ALLOWED = {"CC0", "CC BY 2.0", "CC BY 3.0", "CC BY 4.0", "CC BY-SA 2.0", "CC BY-SA 3.0", "CC BY-SA 4.0"}


@pytest.mark.parametrize("photo", PHOTOS["photos"], ids=lambda photo: photo["file"])
def test_every_photo_matches_its_hash_and_has_attribution(photo):
    data = (DATA / "photos" / photo["file"]).read_bytes()
    assert hashlib.sha256(data).hexdigest() == photo["sha256"]
    assert photo["license"] in ALLOWED
    assert photo["author"]
    assert photo["source_page"].startswith("https://commons.wikimedia.org/wiki/File:")


def test_gap_annotations_fit_their_images_and_cover_each_gap_photo():
    images = {image["id"]: image for image in GAPS["images"]}
    gap_photos = {photo["file"] for photo in PHOTOS["photos"] if photo["use"].startswith("gap")}
    assert {image["file_name"] for image in images.values()} == gap_photos
    for image in images.values():
        stored = cv2.imread(str(DATA / "photos" / image["file_name"]))
        assert stored.shape[:2] == (image["height"], image["width"])
    for annotation in GAPS["annotations"]:
        image = images[annotation["image_id"]]
        x, y, width, height = annotation["bbox"]
        assert width > 0
        assert height > 0
        assert x >= 0
        assert y >= 0
        assert x + width <= image["width"]
        assert y + height <= image["height"]
        assert annotation["iscrowd"] == (annotation["category_id"] == 2)


def test_gap_splits_keep_tuning_photos_apart():
    splits = {image["file_name"]: image["split"] for image in GAPS["images"]}
    uses = {photo["file"]: photo["use"] for photo in PHOTOS["photos"]}
    for name, split in splits.items():
        assert uses[name] == f"gap-{split}"


def test_frozen_subsets_are_reproducible_from_the_seed():
    frozen = json.loads(SUBSETS.read_text(encoding="utf-8"))
    assert frozen["seed"] == SEED
    for split, size in SIZES.items():
        names = frozen["subsets"][split]
        assert len(names) == size == len(set(names))
        assert all(name.startswith(f"{split}_") for name in names)
    pool = [f"val_{index}.jpg" for index in range(588)]
    assert draw_subset(pool, 40, SEED) == draw_subset(list(reversed(pool)), 40, SEED)
    assert not set(frozen["subsets"]["val"]) & set(frozen["subsets"]["test"])


def test_sku110k_boxes_are_grouped_per_image(tmp_path):
    from backend.evaluation.sku110k import load_boxes

    (tmp_path / "annotations").mkdir()
    (tmp_path / "annotations" / "annotations_val.csv").write_text(
        "val_1.jpg,10,20,30,40,object,100,100\nval_1.jpg,50,20,70,40,object,100,100\nval_2.jpg,1,2,3,4,object,9,9\n",
        encoding="utf-8")
    boxes = load_boxes("val", tmp_path)
    assert boxes["val_1.jpg"].tolist() == [[10, 20, 30, 40], [50, 20, 70, 40]]
    assert boxes["val_2.jpg"].shape == (1, 4)
