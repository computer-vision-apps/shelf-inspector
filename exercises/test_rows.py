import pytest

from exercises.rows import group_rows

pytestmark = pytest.mark.exercise


def test_two_shelves():
    boxes = [(300, 10, 380, 100), (0, 20, 80, 102), (100, 200, 180, 300), (0, 230, 70, 298)]
    assert group_rows(boxes) == [[1, 0], [3, 2]]


def test_products_of_different_heights_on_one_shelf_stay_together():
    # A tall bottle and a short can stand on the same shelf: same bottom edge, very different centres.
    boxes = [(0, 0, 50, 200), (60, 140, 110, 200), (120, 90, 170, 198)]
    assert group_rows(boxes) == [[0, 1, 2]]


def test_no_boxes_no_rows():
    assert group_rows([]) == []
