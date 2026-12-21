import pytest

from exercises.average_precision import average_precision

pytestmark = pytest.mark.exercise

TRUTH = [(0, 0, 10, 10), (20, 0, 30, 10)]


def test_perfect_detections_score_one():
    assert average_precision([((0, 0, 10, 10), 0.9), ((20, 0, 30, 10), 0.8)], TRUTH) == pytest.approx(1.0)


def test_a_false_positive_ranked_in_the_middle():
    # Ranked: hit, miss, hit. Recall 0.5 at precision 1, then recall 1.0 at precision 2/3.
    detections = [((0, 0, 10, 10), 0.9), ((50, 50, 60, 60), 0.8), ((20, 0, 30, 10), 0.7)]
    assert average_precision(detections, TRUTH) == pytest.approx(0.5 * 1.0 + 0.5 * (2 / 3))


def test_a_duplicate_detection_is_a_false_positive():
    detections = [((0, 0, 10, 10), 0.9), ((0, 0, 10, 9), 0.8)]
    assert average_precision(detections, TRUTH) == pytest.approx(0.5)


def test_scores_decide_the_order_not_the_list_order():
    detections = [((50, 50, 60, 60), 0.1), ((0, 0, 10, 10), 0.9), ((20, 0, 30, 10), 0.8)]
    assert average_precision(detections, TRUTH) == pytest.approx(1.0)


def test_edge_cases():
    assert average_precision([], TRUTH) == 0.0
    with pytest.raises(ValueError, match="truth"):
        average_precision([((0, 0, 1, 1), 0.5)], [])
