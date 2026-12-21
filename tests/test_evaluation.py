import json
import unittest

from backend.inspection.catalog import scene_manifest
from backend.settings import ROOT
from backend.vision.facings import CLASSIFIER, inspect
from tools.evaluate import audit_split, evaluate
from tools.metrics import polygon_iou
from tools.train import load_fixture


class EvaluationTest(unittest.TestCase):
    def test_split_and_expected_failures(self):
        report = evaluate()
        self.assertEqual((report["held_out_scenes"], report["held_out_facings"]), (9, 27))
        results = report["detectors"][CLASSIFIER]
        self.assertEqual(results["classes"]["gap"]["fn"], 1)
        self.assertEqual(results["classes"]["gap"]["fp"], 3)
        self.assertEqual(results["geometry_mean_iou"], 1.0)
        rows = [row for row in results["rows"] if row["scene"] == "test-occluded" and row["facing"] == "A2"]
        self.assertEqual((rows[0]["truth"], rows[0]["prediction"]), ("gap", "occupied"))
        split = scene_manifest()["scenes"]
        split[0]["split"] = "train"
        with self.assertRaisesRegex(ValueError, "crossed"):
            audit_split(split)

    def test_classifier_golden_glare(self):
        scene = scene_manifest()["scenes"][0]
        _, report = inspect(load_fixture(scene), scene["corners"], CLASSIFIER)
        self.assertEqual([f["prediction"] for f in report["findings"]], ["occupied", "gap", "occupied"])
        self.assertTrue(report["findings"][0]["uncertain"])

    def test_polygon_overlap_near_identical_and_disjoint(self):
        first = [[5, 8], [36, 5], [45, 24], [4, 28]]
        nearly_equal = [[x + .0001, y - .0001] for x, y in first]
        far = [[x + 50, y] for x, y in first]
        self.assertEqual(polygon_iou(first, nearly_equal, 100, 100), 1.0)
        self.assertEqual(polygon_iou(first, far, 100, 100), 0.0)

    def test_public_locale_is_strict_json(self):
        def unique_pairs(pairs):
            result = dict(pairs)
            self.assertEqual(len(result), len(pairs))
            return result

        model = json.loads((ROOT / "public" / "shelf-inspector.model.json").read_text(encoding="utf-8"),
                           object_pairs_hook=unique_pairs)
        self.assertEqual(model["schemaVersion"], 1)
        default = model["locales"][model["defaultLocale"]]
        self.assertTrue(default["label.gap"])
        for locale in model["locales"].values():
            self.assertEqual(set(locale), set(default))
