"""Guard exported image validity and compare failed suite subchecks independently."""

from pathlib import Path
from tempfile import TemporaryDirectory
import unittest

import cv2
import numpy as np
from PIL import Image

from probe_warmth_development_workbench import compare_checks, digest, read_export


class ComparisonTests(unittest.TestCase):
    def test_records_new_failure_when_a_different_subcheck_improves(self):
        baseline = {"wall/mit": {"style": False, "off": True}}
        candidate = {"wall/mit": {"style": True, "off": False}}
        self.assertEqual(compare_checks(baseline, candidate),
                         {"wall/mit": {"gained": ["style"], "lost": ["off"]}})

    def test_rejects_missing_cases_or_subchecks(self):
        baseline = {"skin/2-from-3": {"cheek": True}}
        for candidate in ({}, {"skin/2-from-3": {}}, {"skin/2-from-3": {"cheek": True, "extra": False}}):
            with self.subTest(candidate=candidate), self.assertRaises(ValueError):
                compare_checks(baseline, candidate)


class ExportTests(unittest.TestCase):
    def test_requires_verified_native_rgb8_png(self):
        with TemporaryDirectory() as directory:
            path = Path(directory) / "export.png"
            Image.new("RGB", (6, 4)).save(path)
            self.assertEqual(read_export(path, digest(path), (4, 6, 3)).shape, (4, 6, 3))
            with self.assertRaises(ValueError):
                read_export(path, "0"*64, (4, 6, 3))
            with self.assertRaises(ValueError):
                read_export(path, digest(path), (6, 4, 3))
            Image.new("RGBA", (6, 4)).save(path)
            with self.assertRaises(ValueError):
                read_export(path, digest(path), (4, 6, 3))
            Image.new("RGB", (6, 4)).save(path, format="JPEG")
            with self.assertRaises(ValueError):
                read_export(path, digest(path), (4, 6, 3))

    def test_rejects_rgb_png_that_pillow_decodes_to_eight_bits(self):
        with TemporaryDirectory() as directory:
            path = Path(directory) / "export.png"
            self.assertTrue(cv2.imwrite(str(path), np.zeros((4, 6, 3), dtype=np.uint16)))
            with self.assertRaises(ValueError):
                read_export(path, digest(path), (4, 6, 3))


if __name__ == "__main__":
    unittest.main()
