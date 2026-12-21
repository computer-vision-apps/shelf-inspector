"""Gap scoring rules and the brightness-grid baseline."""

import numpy as np
import pytest

from backend.evaluation.gaps import GapCounts, brightness_grid, score_gaps, summary


def test_centre_in_gap_counts_split_predictions_once_for_recall():
    labelled = np.array([[0, 0, 400, 100], [600, 0, 800, 100]], float)
    predicted = np.array([[0, 0, 190, 100], [210, 0, 400, 100], [450, 0, 550, 100]], float)
    counts = score_gaps(predicted, np.array([0.9, 0.8, 0.7]), labelled, np.zeros((0, 4)))
    assert (counts.predictions, counts.correct, counts.found, counts.labelled) == (3, 2, 1, 2)
    assert counts.iou_matches == 1  # one half of the long gap overlaps it by more than 0.3


def test_predictions_centred_in_an_ignore_region_are_dropped():
    counts = score_gaps(np.array([[0, 0, 10, 10]], float), np.array([0.5]), np.zeros((0, 4)),
                        np.array([[0, 0, 20, 20]], float))
    assert counts.predictions == 0


def test_summary_rates():
    result = summary(GapCounts(predictions=4, correct=2, labelled=5, found=2, iou_matches=1), images=2)
    assert result["precision"] == 0.5
    assert result["recall"] == 0.4
    assert result["f1"] == pytest.approx(0.4444, abs=1e-4)
    assert result["false_positives_per_image"] == 1.0
    assert summary(GapCounts(0, 0, 0, 0, 0), 1)["f1"] == 0.0


def test_brightness_grid_merges_bright_cells_into_one_candidate():
    image = np.full((120, 160, 3), 40, np.uint8)
    image[0:30, 0:40] = 220  # the top-left 4 x 3 cells of a 16 x 12 grid
    boxes, scores = brightness_grid(image)
    np.testing.assert_allclose(boxes, [[0, 0, 40, 30]])
    assert scores[0] == 1.0
    assert brightness_grid(np.zeros((120, 160, 3), np.uint8))[0].shape == (0, 4)
