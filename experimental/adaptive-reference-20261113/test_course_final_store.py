import json
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

import numpy as np
from PIL import Image
import torch

from reference_color_app.lut import apply_mapping
import course_tone
from course_final_store import FinalCourseStore, PreparedTone
from spatial_render import PreparedSpatial
from spatial_jobs import SpatialJobs, validate_mp4_quality


class FakeEngine:
    device = torch.device("cpu")
    profile = "multiref-v1"

    def prepare(self, a, b):
        return PreparedSpatial(self, torch.ones((1, 13, 8, 16, 16)), {"test": True})


class FakeCurve:
    def curve(self, image):
        x = np.linspace(0., 1., 17, dtype=np.float32)
        return np.stack([x**.9, x, x**1.1, 1.2+0*x], axis=1)


class CourseStoreTest(unittest.TestCase):
    def setUp(self):
        workspace = tempfile.TemporaryDirectory()
        self.addCleanup(workspace.cleanup)
        self.root = Path(workspace.name)
        self.store = FinalCourseStore(self.root/"course", FakeEngine(), monochrome_reference=True)
        self.a = np.random.default_rng(42).integers(4, 221, (80, 100, 3), dtype=np.uint8)
        self.x = self.add(self.a)
        self.ref = self.add(self.a[:, ::-1])

    def add(self, array):
        file = self.root/"image.png"
        Image.fromarray(array).save(file)
        return self.store.add_media(file)["id"]

    def test_default_baseline_stays_spatial_even_after_curve(self):
        with patch.object(course_tone, "model", return_value=FakeCurve()):
            tone = self.store.analyze(self.x, self.ref, strategy="tone")
        self.assertTrue(self.store.supports_fixed_cube(tone))
        self.assertIsInstance(self.store.get_prepared(tone["id"]), PreparedTone)
        base = self.store.analyze(self.x, self.ref)
        self.assertTrue(base["cache_hit"])
        self.assertEqual(base["diagnostics"]["course"]["route"], "spatial")
        self.assertFalse(self.store.supports_fixed_cube(base))
        with self.assertRaises(ValueError):
            SpatialJobs(self.store).start_export(base["id"], self.x, 1., "cube")
        self.assertEqual(self.store.save_project(tone["id"], 1., {"kind": "cube"})["mapping"]["id"], tone["id"])
        with self.assertRaises(ValueError):
            self.store.save_project(base["id"], 1., {"kind": "cube"})

    def test_curve_cube_preview_and_manual_render(self):
        with patch.object(course_tone, "model", return_value=FakeCurve()):
            tone = self.store.analyze(self.x, self.ref, strategy="tone")["id"]
        x = self.a
        y = self.store.render(tone, x, 1., preview=True)
        self.assertFalse(np.array_equal(x, y))
        np.testing.assert_array_equal(x, self.store.render(tone, x, 0, preview=True))
        np.testing.assert_array_equal(y, self.store.get_prepared(tone).apply(x, 1.))
        replay = apply_mapping(x, self.store.get_mapping(tone), 1.)
        self.assertLessEqual(np.abs(replay.astype(np.int16)-y).max(), 2)
        blend = self.store.render(tone, x, .5, preview=True)
        self.assertLessEqual(np.abs((x.astype(float)+y)/2 - blend).max(), .51)
        self.assertFalse(np.array_equal(blend, self.store.render(tone, x, .5, {"basic": {"brightness": 15}})))

    def test_identity_black_white_and_certified_take_priority_without_optional_weights(self):
        neutral = self.add(np.repeat(self.a[:, :, :1], 3, axis=2))
        matched = self.add(self.a+np.array([9, 1, 0], dtype=np.uint8))
        for source, route in ((self.x, "identity"), (neutral, "monochrome"), (matched, "aligned")):
            with patch.object(course_tone, "model", side_effect=AssertionError("should not use model")):
                result = self.store.analyze(self.x, source, strategy="tone")
            self.assertEqual(result["diagnostics"]["course"]["route"], route)
            self.assertEqual(self.store.supports_fixed_cube(result), route == "aligned")

    def test_unavailable_weights_or_changed_record_never_substitute_an_identity_cube(self):
        with patch.object(course_tone, "WEIGHTS", (self.root/"missing",)):
            with self.assertRaisesRegex(ValueError, "13 号"):
                self.store.analyze(self.x, self.ref, strategy="tone")
        record = self.store.analyze(self.x, self.ref)
        record["diagnostics"]["course"]["route"] = "tone"
        self.store._record("mappings", record["id"]).write_text(json.dumps(record), encoding="utf-8")
        with self.assertRaisesRegex(ValueError, "重新分析"):
            self.store.get_mapping(record["id"])

    def test_quality_validation_and_invalid_course_options(self):
        self.assertEqual(validate_mp4_quality("mp4", "fine"), "fine")
        for kind, value in (("png", "fine"), ("mp4", "fast"), ("mov", 2)):
            with self.assertRaises(ValueError):
                validate_mp4_quality(kind, value)
        for kwargs in ({"strategy": "guess"}, {"auto_frame": 1}):
            with self.assertRaises(ValueError):
                self.store.analyze(self.x, self.ref, **kwargs)


if __name__ == "__main__":
    unittest.main()
