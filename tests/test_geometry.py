import hashlib
import unittest

import cv2
import numpy as np

from backend.inspection.catalog import scene_manifest
from backend.settings import DATA
from backend.vision.facings import inspect_baseline
from backend.vision.geometry import ROUND_TRIP_PX, map_points, rectify


class FirstShelfTest(unittest.TestCase):
    def setUp(self):
        self.scene = next(row for row in scene_manifest()["scenes"] if row["id"] == "glare-before")
        data = (DATA / self.scene["path"]).read_bytes()
        self.assertEqual(hashlib.sha256(data).hexdigest(), self.scene["sha256"])
        self.image = cv2.imdecode(np.frombuffer(data, np.uint8), cv2.IMREAD_COLOR)

    def test_round_trip(self):
        _, matrix, inverse = rectify(self.image, self.scene["corners"])
        points = [p for row in self.scene["truth"] for p in row["source_polygon"]]
        restored = map_points(map_points(points, matrix), inverse)
        errors = np.linalg.norm(restored - points, axis=1)
        self.assertLessEqual(float(max(errors)), ROUND_TRIP_PX)
        np.testing.assert_allclose(map_points([self.scene["corners"][2]], matrix), [[719, 359]], atol=ROUND_TRIP_PX)

    def test_detectors_keep_glare_failure(self):
        findings = inspect_baseline(self.image, self.scene["corners"])
        self.assertEqual([x["label"] for x in self.scene["truth"]], ["occupied", "gap", "occupied"])
        self.assertEqual([x["prediction"] for x in findings], ["gap", "gap", "occupied"])
        np.testing.assert_allclose([x["source_polygon"] for x in findings],
                                   [x["source_polygon"] for x in self.scene["truth"]], atol=ROUND_TRIP_PX)
