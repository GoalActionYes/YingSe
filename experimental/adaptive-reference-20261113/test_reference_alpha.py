"""Reference alpha regressions at the store and frame-render entry points."""
import tempfile
import unittest
from pathlib import Path

import numpy as np
from PIL import Image, features

from spatial_jobs import grade_video_frame
from spatial_store import SpatialStore
from test_spatial_store import FakeEngine


class RecordingEngine(FakeEngine):
    def prepare(self, target, reference):
        self.last_target = target.copy()
        self.last_reference = reference.copy()
        return super().prepare(target, reference)


class ReferenceAlphaTests(unittest.TestCase):
    def setUp(self):
        directory = tempfile.TemporaryDirectory()
        self.addCleanup(directory.cleanup)
        self.root = Path(directory.name)
        self.engine = RecordingEngine()
        self.store = SpatialStore(self.root / "data", self.engine, identity_tag="alpha-test")

    def add(self, name, image, *, extension="png", **options):
        path = self.root / f"{name}.{extension}"
        image.save(path, **options)
        return self.store.add_media(path)["id"]

    def padded(self, color, size=(34, 25), bounds=(4, 3, 30, 21)):
        image = Image.new("RGBA", size, (*color, 0))
        image.paste((180, 120, 40, 255), bounds)
        return image

    def test_invisible_border_cannot_change_reference_analysis(self):
        target = self.add("target", Image.new("RGB", (64, 48), (90, 110, 125)))
        original = self.add("original", Image.new("RGB", (26, 18), (180, 120, 40)))
        base = self.store.analyze(target, original)
        expected = self.engine.last_reference.copy()
        for color in ((0, 0, 0), (255, 0, 180)):
            with self.subTest(color=color):
                reference = self.add("transparent", self.padded(color))
                record = self.store.analyze(target, reference)
                np.testing.assert_array_equal(self.engine.last_reference, expected)
                self.assertEqual(record["diagnostics"]["grid_sha256"], base["diagnostics"]["grid_sha256"])

    def test_irregular_alpha_reference_hides_rgb_at_zero_coverage(self):
        target = self.add("target", Image.new("RGB", (64, 48), (90, 110, 125)))
        samples = []
        for color in ((0, 0, 0), (255, 0, 180)):
            image = self.padded(color)
            image.putpixel((7, 7), (*color, 0))
            image.putpixel((7, 8), (65, 105, 145, 128))
            self.store.analyze(target, self.add(f"irregular-{color[0]}", image))
            samples.append(self.engine.last_reference.copy())
        np.testing.assert_array_equal(samples[0], samples[1])

    @unittest.skipUnless(features.check("webp"), "Pillow was built without WebP support")
    def test_webp_reference_matches_png_and_keeps_target_pixels(self):
        target = self.add("target", Image.new("RGB", (64, 48), (90, 110, 125)))
        for irregular in (False, True):
            with self.subTest(irregular=irregular):
                for color in ((0, 0, 0), (255, 0, 180)):
                    image = self.padded(color)
                    if irregular:
                        image.putpixel((7, 7), (*color, 0))
                        image.putpixel((7, 8), (65, 105, 145, 128))
                    reference = self.add("baseline", image)
                    reference_webp = self.add("reference", image, extension="webp", lossless=True, exact=True)
                    self.store.analyze(target, reference)
                    expected = self.engine.last_reference.copy()
                    self.store.analyze(target, reference_webp)
                    np.testing.assert_array_equal(self.engine.last_reference, expected)
                    decoded, _ = self.store.decode(self.store.get_media(reference_webp))
                    np.testing.assert_array_equal(decoded, np.asarray(image.convert("RGB")))

    @unittest.skipUnless(features.check("webp"), "Pillow was built without WebP support")
    def test_webp_alpha_allows_same_frame_cube(self):
        self.engine.profile = "multiref-v1"
        source = np.random.default_rng(25).integers(65, 190, size=(96, 96, 3), dtype=np.uint8)
        target = self.add("frame", Image.fromarray(source))
        reference = Image.fromarray(source + np.array([12, 5, 3], np.uint8)).convert("RGBA")
        reference.paste((255, 0, 180, 0), (26, 20, 70, 78))
        webp = self.add("masked", reference, extension="webp", lossless=True, exact=True)
        record = self.store.analyze(target, webp)
        self.assertTrue(record["diagnostics"]["certified_aligned"]["accepted"])
        self.assertTrue(self.store.supports_fixed_cube(record))

    def test_irregular_alpha_can_keep_valid_same_frame_cube(self):
        self.engine.profile = "multiref-v1"
        source = np.random.default_rng(25).integers(65, 190, size=(96, 96, 3), dtype=np.uint8)
        target = self.add("frame", Image.fromarray(source))
        reference = Image.fromarray(source + np.array([12, 5, 3], np.uint8)).convert("RGBA")
        reference.paste((255, 0, 180, 0), (43, 39, 58, 53))
        record = self.store.analyze(target, self.add("same-frame-mask", reference))
        self.assertTrue(record["diagnostics"]["certified_aligned"]["accepted"])
        self.assertTrue(self.store.supports_fixed_cube(record))

    def test_alpha_role_and_exact_identity(self):
        image = self.padded((255, 0, 180))
        target = self.add("same", image)
        full, _ = self.store.decode(self.store.get_media(target))
        np.testing.assert_array_equal(full, np.asarray(image.convert("RGB")))
        record = self.store.analyze(target, target)
        self.assertTrue(record["diagnostics"]["exact_identity"])
        rgb_copy = self.add("same-rgb", image.convert("RGB"))
        record = self.store.analyze(rgb_copy, target)
        self.assertTrue(record["diagnostics"]["exact_identity"])
        ref = self.add("visible", image.crop((4, 3, 30, 21)).convert("RGB"))
        record = self.store.analyze(ref, target)
        self.assertTrue(record["diagnostics"]["exact_identity"])

    def test_opaque_black_full_canvas_alpha_and_empty_keep_their_canvas(self):
        target = self.add("target", Image.new("RGB", (40, 40), (40, 80, 160)))
        opaque = self.padded((0, 0, 0)).convert("RGB")
        partial = Image.new("RGBA", (34, 25), (70, 60, 50, 128))
        transparent = Image.new("RGBA", (34, 25), (70, 60, 50, 0))
        for name, image in (("black", opaque), ("partial", partial), ("clear", transparent)):
            with self.subTest(name=name):
                ref = self.add(name, image)
                self.store.analyze(target, ref)
                np.testing.assert_array_equal(self.engine.last_reference, np.asarray(image.convert("RGB")))

    def test_palette_and_gray_png_transparency(self):
        target = self.add("target", Image.new("RGB", (40, 40)))
        palette = Image.new("P", (34, 25), 0)
        palette.putpalette([0, 0, 0, 140, 65, 25] + [0] * 762)
        palette.paste(1, (4, 3, 30, 21))
        gray = Image.new("LA", (34, 25), (12, 0))
        gray.paste((110, 255), (4, 3, 30, 21))
        for name, image, options in (("palette", palette, {"transparency": 0}), ("gray", gray, {})):
            with self.subTest(name=name):
                ref = self.add(name, image, **options)
                self.store.analyze(target, ref)
                np.testing.assert_array_equal(self.engine.last_reference,
                                              np.asarray(image.crop((4, 3, 30, 21)).convert("RGB")))

    def test_video_preserves_frames_equal_to_either_reference_geometry(self):
        canvas = np.asarray(self.padded((180, 0, 90)).convert("RGB"))
        reference = canvas[3:21, 4:30]
        for frame in (canvas, reference):
            np.testing.assert_array_equal(
                grade_video_frame(self.engine, frame, reference, .8, None, original_reference=canvas),
                frame,
            )


if __name__ == "__main__":
    unittest.main()
