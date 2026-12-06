"""Detection metrics against cases worked out by hand."""

import math

import numpy as np
import pytest

from backend.evaluation.metrics import average_precision, match, operating_point
from backend.vision.boxes import iou_matrix, nms


def test_iou_of_overlapping_disjoint_and_identical_boxes():
    first = np.array([[0, 0, 10, 10]], float)
    second = np.array([[5, 0, 15, 10], [20, 20, 30, 30], [0, 0, 10, 10]], float)
    # Overlap 5 x 10 = 50; union 100 + 100 - 50 = 150.
    np.testing.assert_allclose(iou_matrix(first, second), [[50 / 150, 0.0, 1.0]])


def test_iou_with_no_boxes_is_empty():
    assert iou_matrix(np.zeros((0, 4)), np.zeros((3, 4))).shape == (0, 3)


def test_nms_keeps_the_best_of_overlapping_boxes_and_separate_boxes():
    boxes = np.array([[0, 0, 10, 10], [1, 0, 11, 10], [30, 30, 40, 40]], float)
    kept = nms(boxes, np.array([0.6, 0.9, 0.5]), 0.5)
    assert kept.tolist() == [1, 2]


def test_matching_includes_iou_of_exactly_half():
    truth = np.array([[0, 0, 12, 10], [0, 20, 12, 30]], float)
    detections = np.array([[4, 0, 16, 10], [5, 20, 17, 30]], float)
    assert match(detections, np.array([0.9, 0.8]), truth).true_positive.tolist() == [True, False]


def test_matching_counts_a_duplicate_as_a_false_positive():
    truth = np.array([[0, 0, 10, 10], [20, 0, 30, 10]], float)
    detections = np.array([[0, 0, 10, 10], [0, 0, 10, 9], [20, 0, 30, 10]], float)
    result = match(detections, np.array([0.9, 0.8, 0.7]), truth)
    assert result.true_positive.tolist() == [True, False, True]


def test_average_precision_on_a_worked_example():
    # Two objects. Ranked detections: hit (0.9), miss (0.8), hit (0.7).
    # Precision envelope is 1.0 up to recall 0.5 and 2/3 up to recall 1.0.
    truth = np.array([[0, 0, 10, 10], [20, 0, 30, 10]], float)
    detections = np.array([[0, 0, 10, 10], [50, 50, 60, 60], [20, 0, 30, 10]], float)
    result = match(detections, np.array([0.9, 0.8, 0.7]), truth)
    expected = (51 * 1.0 + 50 * (2 / 3)) / 101
    assert average_precision([result]) == pytest.approx(expected)


def test_average_precision_is_one_for_perfect_detections_and_nan_without_objects():
    truth = np.array([[0, 0, 10, 10]], float)
    assert average_precision([match(truth, np.array([0.5]), truth)]) == pytest.approx(1.0)
    assert math.isnan(average_precision([match(truth, np.array([0.5]), np.zeros((0, 4)))]))


def test_operating_point_counts():
    truth = np.array([[0, 0, 10, 10], [20, 0, 30, 10]], float)
    detections = np.array([[0, 0, 10, 10], [50, 50, 60, 60]], float)
    point = operating_point([match(detections, np.array([0.9, 0.4]), truth)], 0.5)
    assert (point.true_positives, point.false_positives, point.false_negatives) == (1, 0, 1)
    assert point.precision == 1.0
    assert point.recall == 0.5
