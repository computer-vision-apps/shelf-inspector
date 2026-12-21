"""Embedding-based category matching and data-driven planograms."""

import numpy as np
import pytest
from pydantic import ValidationError

from backend.inspection.planogram import Planogram, available, load
from backend.vision.matching import Gallery, category_scores, is_misplaced, match_categories

GALLERY = Gallery(np.array([[1, 0], [0.8, 0.6], [0, 1], [0.6, 0.8]], np.float32),
                  ["drinks", "drinks", "snacks", "snacks"])


def test_category_score_is_the_mean_of_the_top_k_similarities():
    scores = category_scores(np.array([[1, 0]], np.float32), GALLERY, k=2)
    np.testing.assert_allclose(scores, [[0.9, 0.3]])  # drinks: (1.0 + 0.8) / 2; snacks: (0.0 + 0.6) / 2
    np.testing.assert_allclose(category_scores(np.array([[1, 0]], np.float32), GALLERY, k=1), [[1.0, 0.6]])


def test_a_product_is_flagged_only_when_another_category_wins_by_the_margin():
    crop = np.array([[1, 0]], np.float32)
    [found] = match_categories(crop, GALLERY, ["snacks"], k=2)
    assert found.best == "drinks"
    assert found.margin == pytest.approx(0.6)
    assert is_misplaced(found, "snacks", margin=0.5)
    assert not is_misplaced(found, "snacks", margin=0.7)
    [placed] = match_categories(crop, GALLERY, ["drinks"], k=2)
    assert not is_misplaced(placed, "drinks", margin=0.0)
    [unknown] = match_categories(crop, GALLERY, ["household"], k=2)
    assert not is_misplaced(unknown, "household", margin=0.0)


def test_gallery_round_trip(tmp_path):
    GALLERY.save(tmp_path / "gallery.npz")
    loaded = Gallery.load(tmp_path / "gallery.npz")
    assert loaded.labels == GALLERY.labels
    assert loaded.categories == ["drinks", "snacks"]


def planogram(rows):
    return Planogram(id="test-layout", version=1, title="Test", note="", rows=rows)


def test_products_get_the_category_of_their_row_band_and_segment():
    layout = planogram([{"segments": [{"category": "snacks", "share": 1}]},
                        {"segments": [{"category": "drinks", "share": 0.5}, {"category": "pantry", "share": 0.5}]}])
    boxes = np.array([[10, 0, 50, 90], [10, 110, 50, 200], [150, 110, 190, 200]], float)
    assert layout.expected(boxes, width=200) == ["snacks", "drinks", "pantry"]
    assert layout.expected(np.zeros((0, 4)), width=200) == []


def test_row_shares_must_add_up_and_ids_are_restricted():
    with pytest.raises(ValidationError, match="add up"):
        planogram([{"segments": [{"category": "snacks", "share": 0.5}]}])
    with pytest.raises(ValidationError):
        Planogram(id="Bad ID!", version=1, title="", note="", rows=[{"segments": [{"category": "snacks", "share": 1}]}])


def test_the_shipped_demo_layout_loads():
    assert "household-bay-demo" in available()
    assert load("household-bay-demo").rows[1].segments[1].category == "drinks"
    with pytest.raises(KeyError):
        load("missing-layout")


def test_region_rules_label_crops_and_size_rules_drop_shelf_sections():
    from backend.evaluation.categories import bevorratung, label, pekela, tesco_reference, tesco_test, usable

    assert tesco_test(100, 100) is None
    assert tesco_test(500, 200) == "snacks"
    assert tesco_test(500, 1500) == "household"
    assert tesco_test(500, 800) is None
    assert tesco_reference(500, 800) == "household"
    assert pekela(100, 700) == "household"
    assert pekela(100, 100) is None
    assert bevorratung(100, 0) == "pantry"
    assert label(np.array([[400, 100, 600, 300]], float), tesco_test) == ["snacks"]
    boxes = np.array([[0, 0, 50, 80], [0, 0, 10, 10], [0, 0, 900, 900], [0, 0, 300, 30]], float)
    assert usable(boxes, 1000, 1000).tolist() == [True, False, False, False]
