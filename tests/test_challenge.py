import hashlib
import json
import unittest

from backend.settings import DATA
from backend.vision.facings import BASELINE, CLASSIFIER
from tools.challenge import evaluate_challenge, fixture


class ChallengeTest(unittest.TestCase):
    def test_shared_scene_and_reproducible_row_truth(self):
        blob, rows = fixture()
        manifest = json.loads((DATA / "challenge-v1.json").read_text(encoding="utf-8"))
        self.assertEqual(manifest["scenes"], rows)
        self.assertEqual(blob, (DATA / rows[0]["path"]).read_bytes())
        self.assertEqual(len({row["scene"] for row in rows}), 1)
        self.assertEqual({row["split"] for row in rows}, {"test"})
        self.assertEqual({row["sha256"] for row in rows}, {hashlib.sha256(blob).hexdigest()})
        self.assertGreater(min(point[1] for point in rows[1]["corners"]),
                           max(point[1] for point in rows[0]["corners"]))
        self.assertEqual(rows[0]["truth"][2]["observed_category"], "pantry")
        self.assertEqual(rows[1]["truth"][2]["observed_category"], "drinks")

    def test_frozen_detectors_on_both_rows(self):
        _, rows = fixture()
        result = evaluate_challenge(rows)
        for detector in (BASELINE, CLASSIFIER):
            with self.subTest(detector=detector):
                self.assertEqual(result[detector]["classes"]["gap"],
                                 {"tp": 2, "fp": 0, "fn": 0, "precision": 1.0, "recall": 1.0})
                self.assertEqual(result[detector]["geometry_mean_iou"], 1.0)
