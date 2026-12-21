"""Tiling, coordinate mapping, candidate selection, rows and gaps, without the real model."""

import numpy as np
import pytest
from conftest import SquareDetector

from backend.vision import owlv2
from backend.vision.embedding import normalize, prepare_crop
from backend.vision.gaps import GapSettings, ShelfScene, find_gaps
from backend.vision.owlv2 import decode_boxes, preprocess
from backend.vision.products import DetectorSettings, collect, select, suppress_containers
from backend.vision.rows import cluster_rows
from backend.vision.tiling import Tile, inside_tile, plan_tiles, to_source

GROUPS = {"product": [0], "empty": [1]}


def squares_image(width=1600, height=1200, size=60):
    image = np.zeros((height, width, 3), np.uint8)
    boxes = []
    for y in range(100, height - size, 300):
        for x in range(90, width - size, 210):
            image[y:y + size, x:x + size] = 255
            boxes.append([x, y, x + size, y + size])
    return image, np.asarray(boxes, float)


def test_tiles_cover_the_image_with_overlap_and_stay_inside_it():
    tiles = plan_tiles(4000, 3000, 2)
    assert len(tiles) == 4
    covered = np.zeros((3000, 4000), bool)
    for tile in tiles:
        assert tile.x + tile.width <= 4000
        assert tile.y + tile.height <= 3000
        covered[tile.y:tile.y + tile.height, tile.x:tile.x + tile.width] = True
    assert covered.all()
    assert tiles[1].x < tiles[0].x + tiles[0].width  # neighbours overlap
    assert plan_tiles(800, 600, 1) == [Tile(0, 0, 800, 600)]


def test_bad_tiling_requests_are_refused():
    with pytest.raises(ValueError, match="tiling"):
        plan_tiles(0, 100, 2)
    with pytest.raises(ValueError, match="tiling"):
        plan_tiles(100, 100, 5)


def test_tile_boxes_map_back_to_source_pixels():
    tile = Tile(700, 300, 900, 900)
    np.testing.assert_allclose(to_source(np.array([[10.0, 20, 50, 60]]), tile), [[710, 320, 750, 360]])


def test_boxes_on_an_inner_tile_edge_are_left_to_the_neighbour():
    tile = Tile(0, 0, 1000, 1000)
    boxes = np.array([[100, 100, 200, 200], [950, 100, 999, 200]], float)
    keep = inside_tile(boxes, tile, width=2000, height=1000, margin=20)
    assert keep.tolist() == [True, False]
    assert inside_tile(boxes, tile, width=1000, height=1000, margin=20).tolist() == [True, True]


@pytest.mark.parametrize("tiles", [1, 2])
def test_detections_from_every_tile_land_on_the_source_objects(tiles):
    image, truth = squares_image()
    detector = SquareDetector()
    candidates = collect(image, detector, tiles)
    detections = select(candidates, DetectorSettings(tiles_per_side=tiles, groups=GROUPS))
    assert len(detector.calls) == (1 if tiles == 1 else 4)
    found = sorted(map(tuple, detections.products.round().tolist()))
    assert found == sorted(map(tuple, truth.tolist()))


def test_oversized_and_container_boxes_are_removed():
    boxes = np.array([[0, 0, 100, 100], [10, 10, 30, 30], [40, 10, 60, 30], [70, 10, 90, 30]], float)
    assert suppress_containers(boxes).tolist() == [False, True, True, True]
    assert suppress_containers(boxes[1:]).tolist() == [True, True, True]


def test_rows_group_by_height_and_sort_left_to_right():
    boxes = np.array([[300, 10, 380, 90], [0, 12, 80, 92], [100, 200, 180, 290], [0, 205, 70, 285]], float)
    rows = cluster_rows(boxes)
    assert [row.members.tolist() for row in rows] == [[1, 0], [3, 2]]
    assert rows[0].median_width == pytest.approx(80)
    assert cluster_rows(np.zeros((0, 4))) == []


def scene(image, products, scores, empty=None, empty_scores=None, settings=None):
    empty = np.zeros((0, 4)) if empty is None else empty
    empty_scores = np.zeros(0) if empty_scores is None else empty_scores
    return ShelfScene(image, products, scores, empty, empty_scores, 0.15, settings or GapSettings(full_width=False))


def test_a_wide_space_between_products_is_a_gap_with_a_score():
    image = np.full((200, 1000, 3), 120, np.uint8)
    products = np.array([[0, 50, 100, 150], [100, 50, 200, 150], [400, 50, 500, 150], [500, 50, 600, 150]], float)
    shelf = scene(image, products, np.full(4, 0.9))
    gaps = find_gaps(shelf, cluster_rows(products))
    assert len(gaps) == 1
    gap = gaps[0]
    assert gap.box == (200, 50, 400, 150)
    assert gap.width_ratio == 2.0
    assert gap.score == 1.0
    assert gap.reason == "wide-space"
    assert not gap.uncertain


def test_full_width_rows_also_count_empty_shelf_up_to_the_photo_edge():
    image = np.full((200, 1000, 3), 120, np.uint8)
    products = np.array([[300, 50, 400, 150], [400, 50, 500, 150], [500, 50, 600, 150]], float)
    shelf = scene(image, products, np.full(3, 0.9), settings=GapSettings(full_width=True))
    boxes = sorted(gap.box[:3:2] for gap in find_gaps(shelf, cluster_rows(products)))
    assert boxes == [(0.0, 300.0), (600.0, 1000.0)]
    thin = scene(image, products, np.full(3, 0.9), settings=GapSettings(full_width=True, min_row_products=4))
    assert find_gaps(thin, cluster_rows(products)) == []


def test_glare_texture_weak_neighbours_and_bare_shelf_are_reported():
    image = np.full((400, 1000, 3), 120, np.uint8)
    image[50:150, 220:380] = 255  # clipped highlight inside the first gap
    products = np.array([[0, 50, 100, 150], [100, 50, 200, 150], [400, 50, 500, 150],
                         [0, 250, 100, 350], [250, 250, 350, 350]], float)
    scores = np.array([0.9, 0.9, 0.9, 0.16, 0.17])
    empty = np.array([[600, 240, 950, 360]], float)
    gaps = find_gaps(scene(image, products, scores, empty, np.array([0.4])), cluster_rows(products))
    reasons = {gap.reason for gap in gaps}
    assert "glare" in reasons
    assert "low-confidence" in reasons
    assert any(gap.row == -1 and "empty-detected" in gap.evidence for gap in gaps)
    assert all(gap.uncertain for gap in gaps if gap.reason in {"glare", "low-confidence"})


def test_busy_texture_in_a_space_is_flagged_as_possibly_occluded():
    image = np.full((200, 1000, 3), 120, np.uint8)
    image[50:150, 200:400:4] = 200  # grey stripes: many edges, no clipped highlights
    products = np.array([[0, 50, 100, 150], [100, 50, 200, 150], [400, 50, 500, 150]], float)
    gaps = find_gaps(scene(image, products, np.full(3, 0.9)), cluster_rows(products))
    assert gaps[0].reason == "occluded"


def test_no_products_and_no_empty_detections_give_no_gaps():
    image = np.zeros((100, 100, 3), np.uint8)
    assert find_gaps(scene(image, np.zeros((0, 4)), np.zeros(0)), []) == []


def test_preprocess_pads_to_a_square_and_boxes_scale_back():
    image = np.zeros((480, 960, 3), np.uint8)
    tensor, side = preprocess(image)
    assert tensor.shape == (1, 3, 960, 960)
    assert side == 960
    padding = (owlv2.PAD_VALUE / 255.0 - owlv2.MEAN[0]) / owlv2.STD[0]
    assert tensor[0, 0, 900, 10] == pytest.approx(padding, abs=1e-3)
    boxes = decode_boxes(np.array([[0.5, 0.25, 0.1, 0.1]], np.float32), 1000)
    np.testing.assert_allclose(boxes, [[450, 200, 550, 300]], atol=1e-3)


def test_crops_keep_their_shape_and_embeddings_have_unit_length():
    crop = np.zeros((300, 100, 3), np.uint8)
    assert prepare_crop(crop).shape == (3, 224, 224)
    vectors = normalize(np.array([[3.0, 4.0], [0.0, 2.0]]))
    np.testing.assert_allclose(np.linalg.norm(vectors, axis=1), [1.0, 1.0])
