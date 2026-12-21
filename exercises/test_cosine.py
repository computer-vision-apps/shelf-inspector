import math

import pytest

from exercises.cosine import best_match

pytestmark = pytest.mark.exercise

GALLERY = {"drinks": [[1.0, 0.0], [2.0, 1.0]], "snacks": [[0.0, 3.0]]}


def test_the_closest_direction_wins_regardless_of_length():
    category, score = best_match([10.0, 0.5], GALLERY)
    assert category == "drinks"
    assert score == pytest.approx(10 / math.hypot(10, 0.5))


def test_scores_are_cosines_between_minus_one_and_one():
    category, score = best_match([0.0, -1.0], GALLERY)
    assert category == "drinks"  # cos 0 with [1, 0] beats cos -1 with [0, 3]
    assert score == pytest.approx(0.0)


def test_ties_go_to_the_alphabetically_first_category():
    assert best_match([1.0, 1.0], {"b": [[1.0, 0.0]], "a": [[0.0, 1.0]]})[0] == "a"
