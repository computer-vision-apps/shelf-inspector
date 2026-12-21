import pytest

from exercises.gaps import find_gaps

pytestmark = pytest.mark.exercise

ROW = [(400, 0, 500, 100), (0, 0, 100, 100), (100, 0, 200, 100), (500, 0, 600, 100)]


def test_one_wide_space_between_products():
    assert find_gaps(ROW, left=0, right=600) == [(200, 400)]


def test_the_ends_of_the_shelf_count():
    assert find_gaps(ROW, left=0, right=800) == [(200, 400), (600, 800)]


def test_narrow_spaces_are_not_gaps():
    assert find_gaps(ROW, left=0, right=600, k=2.5) == []


def test_overlapping_boxes_leave_no_gap_between_them():
    boxes = [(0, 0, 120, 100), (100, 0, 220, 100), (330, 0, 450, 100)]
    assert find_gaps(boxes, left=0, right=450) == [(220, 330)]
