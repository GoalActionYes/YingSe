"""Regression checks for the opt-in black-and-white reference endpoint."""

import json
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

import numpy as np
from PIL import Image

from spatial_jobs import grade_video_frame
from spatial_render import PreparedSpatial, finish_spatial
from spatial_store import SpatialStore
from test_spatial_store import FakeEngine


def full_color(rgb, strength):
    return np.broadcast_to(np.array([170, 100, 40], dtype=np.uint8), rgb.shape).copy()


class MonochromeReferenceTests(unittest.TestCase):
    def test_image_selection_cache_identity_and_manual_order(self):
        with tempfile.TemporaryDirectory() as tmp:
            folder = Path(tmp)
            target = full_color(np.empty((9, 12, 3)), 1)
            gray = np.full_like(target, 116)
            tinted = gray.copy()
            tinted[0, 0, 2] += 1
            original = SpatialStore(folder / "data", FakeEngine(), identity_tag="fixture")
            for name, rgb in (("target", target), ("gray", gray), ("tinted", tinted)):
                Image.fromarray(rgb).save(folder / f"{name}.png")
            media = {name: original.add_media(folder / f"{name}.png")["id"]
                     for name in ("target", "gray", "tinted")}
            old = original.analyze(media["target"], media["gray"])
            candidate = SpatialStore(folder / "data", FakeEngine(), identity_tag="fixture",
                                     monochrome_reference=True)
            with self.assertRaises(ValueError):
                candidate.get_prepared(old["id"])
            selected = candidate.analyze(media["target"], media["gray"])
            negative = candidate.analyze(media["target"], media["tinted"])
            same = candidate.analyze(media["target"], media["target"])
            self.assertNotEqual(old["cache_key"], selected["cache_key"])
            self.assertTrue(candidate.analyze(media["target"], media["gray"])["cache_hit"])

            graded = np.full_like(target, 111)
            settings = {"basic": {"temperature": 18, "brightness": 5}}
            with patch.object(PreparedSpatial, "apply", autospec=True,
                              side_effect=lambda _prepared, image, strength: full_color(image, strength)):
                np.testing.assert_array_equal(candidate.render(selected["id"], target, 1), graded)
                for strength in (0., .8, 1.):
                    expected = finish_spatial(target, graded, strength, settings)
                    for preview in (True, False):
                        actual = candidate.render(selected["id"], target, strength, settings, preview=preview)
                        np.testing.assert_array_equal(actual, expected)
                np.testing.assert_array_equal(candidate.render(negative["id"], target, 1), target)
                np.testing.assert_array_equal(candidate.render(same["id"], target, 1), target)

                # Stored project data cannot enable the candidate in the old mode.
                old_path = original._record("mappings", old["id"])
                old["diagnostics"]["reference_monochrome"] = True
                old_path.write_text(json.dumps(old), encoding="utf-8")
                np.testing.assert_array_equal(original.render(old["id"], target, 1), target)

            selected_path = candidate._record("mappings", selected["id"])
            selected["diagnostics"]["reference_monochrome"] = False
            selected_path.write_text(json.dumps(selected), encoding="utf-8")
            with self.assertRaises(ValueError):
                candidate.get_prepared(selected["id"])

            cache_path = candidate.root / "cache" / (selected["cache_key"] + ".json")
            cache = json.loads(cache_path.read_text(encoding="utf-8"))
            del cache["diagnostics"]["reference_monochrome"]
            cache_path.write_text(json.dumps(cache), encoding="utf-8")
            repaired = candidate.analyze(media["target"], media["gray"])
            self.assertFalse(repaired["cache_hit"])
            self.assertTrue(candidate.get_prepared(repaired["id"]).diagnostics["reference_monochrome"])

    def test_video_projection_runs_before_strength_and_manual(self):
        target = full_color(np.empty((9, 12, 3)), 1)
        gray = np.full_like(target, 116)
        graded = np.full_like(target, 111)
        settings = {"basic": {"temperature": 24, "brightness": 8}}
        engine = FakeEngine()
        fixed = engine.prepare(target, gray)
        with patch.object(PreparedSpatial, "apply", autospec=True,
                          side_effect=lambda _prepared, image, strength: full_color(image, strength)):
            for prepared in (None, fixed):
                for strength in (0., .8, 1.):
                    actual = grade_video_frame(engine, target, gray, strength, settings,
                                               fixed_prepared=prepared, monochrome_reference=True)
                    np.testing.assert_array_equal(actual, finish_spatial(target, graded, strength, settings))
            same = grade_video_frame(engine, gray, gray, 1., settings, monochrome_reference=True)
            np.testing.assert_array_equal(same, finish_spatial(gray, gray, 1., settings))
            untouched = grade_video_frame(engine, target, gray, 1., None)
            np.testing.assert_array_equal(untouched, target)



    def test_course_mode_retains_video_routes_and_uses_visible_gray_pixels(self):
        from spatial_workbench import make_spatial_workbench

        with tempfile.TemporaryDirectory() as tmp:
            folder = Path(tmp)
            service = make_spatial_workbench(folder / "data", engine=FakeEngine(),
                                             enhanced=True, monochrome_reference=True)
            self.addCleanup(service.server_close)
            self.assertEqual(service.variant, "multiref-temporal-v1")
            self.assertTrue(service.manager.temporal_enabled)
            rgb = np.full((12, 16, 3), (160, 110, 45), dtype=np.uint8)
            padded = np.zeros((12, 16, 4), dtype=np.uint8)
            padded[..., :3] = [255, 0, 255]
            padded[2:-2, 2:-2, :3] = 116
            padded[2:-2, 2:-2, 3] = 255
            for name, pixels in (("target", rgb), ("reference", padded)):
                Image.fromarray(pixels).save(folder / f"{name}.png")
            target, reference = [service.store.add_media(folder / f"{name}.png")["id"]
                                 for name in ("target", "reference")]
            selected = service.store.analyze(target, reference)
            self.assertTrue(selected["diagnostics"]["reference_monochrome"])


if __name__ == "__main__":
    unittest.main()
