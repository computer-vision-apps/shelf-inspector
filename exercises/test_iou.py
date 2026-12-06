import pytest

from exercises.iou import iou

pytestmark = pytest.mark.exercise


def test_identical_boxes():
    assert iou((0, 0, 10, 10), (0, 0, 10, 10)) == pytest.approx(1.0)


def test_half_overlap():
    # Overlap 5 x 10 = 50. Union 100 + 100 - 50 = 150.
    assert iou((0, 0, 10, 10), (5, 0, 15, 10)) == pytest.approx(1 / 3)


def test_one_third_shift_meets_the_inclusive_match_threshold():
    assert iou((0, 0, 12, 10), (4, 0, 16, 10)) == 0.5


def test_touching_and_separate_boxes_do_not_overlap():
    assert iou((0, 0, 10, 10), (10, 0, 20, 10)) == 0.0
    assert iou((0, 0, 10, 10), (50, 50, 60, 60)) == 0.0


def test_a_box_inside_another():
    assert iou((0, 0, 10, 10), (2, 2, 4, 4)) == pytest.approx(4 / 100)


def test_order_does_not_matter():
    a, b = (3, 1, 9, 7), (5, 0, 12, 4)
    assert iou(a, b) == pytest.approx(iou(b, a))
