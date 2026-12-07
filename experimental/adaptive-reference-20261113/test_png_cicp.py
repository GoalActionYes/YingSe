"""PNG cICP keeps the same working RGB as the equivalent ICC declaration."""

import struct
import tempfile
import unittest
from pathlib import Path

import numpy as np
from PIL import Image, ImageCms, PngImagePlugin

from spatial_store import SpatialStore
from test_spatial_store import FakeEngine


SRGB_PRIMARIES = (31270, 32900, 64000, 33000, 30000, 60000, 15000, 6000)
P3_PRIMARIES = (31270, 32900, 68000, 32000, 26500, 69000, 15000, 6000)


class PngCicpTests(unittest.TestCase):
    def setUp(self):
        directory = tempfile.TemporaryDirectory()
        self.addCleanup(directory.cleanup)
        self.root = Path(directory.name)
        self.store = SpatialStore(self.root / "data", FakeEngine(), identity_tag="png-cicp-test")
        self.rgb = Image.new("RGB", (28, 24), (170, 65, 88))
        self.p3 = Path(__file__).with_name("DisplayP3-v4.icc").read_bytes()
        self.srgb = ImageCms.ImageCmsProfile(ImageCms.createProfile("sRGB")).tobytes()

    def add(self, filename, image, tag=None, icc=None, *, gamma=None, chromaticity=None, standard_srgb=False):
        pnginfo = PngImagePlugin.PngInfo()
        if gamma is not None:
            pnginfo.add(b"gAMA", struct.pack(">I", gamma))
        if chromaticity is not None:
            pnginfo.add(b"cHRM", struct.pack(">8I", *chromaticity))
        if standard_srgb:
            pnginfo.add(b"sRGB", b"\0")
        if tag is not None:
            pnginfo.add(b"cICP", bytes(tag))
        file = self.root / f"{filename}.png"
        image.save(file, pnginfo=pnginfo, icc_profile=icc)
        return self.store.add_media(file)

    def test_p3_tag_matches_p3_icc_and_takes_precedence(self):
        expected, _ = self.store.decode(self.add("p3-icc", self.rgb, icc=self.p3))
        self.assertFalse(np.array_equal(expected, np.asarray(self.rgb)))
        for name, profile in (("cicp-only", None), ("cicp-and-icc", self.srgb)):
            with self.subTest(name=name):
                tagged, _ = self.store.decode(self.add(name, self.rgb, (12, 13, 0, 1), profile))
                np.testing.assert_array_equal(tagged, expected)

    def test_srgb_tag_takes_precedence_over_fallback_profile(self):
        tagged, _ = self.store.decode(self.add("srgb-cicp", self.rgb, (1, 13, 0, 1), self.p3))
        np.testing.assert_array_equal(tagged, np.asarray(self.rgb))

    def test_unsupported_cicp_keeps_existing_fallback(self):
        expected, _ = self.store.decode(self.add("icc", self.rgb, icc=self.p3))
        for tag in ((12, 13, 0, 0), (9, 16, 0, 1), (12, 13, 0), (1, 8, 0, 0), (12, 8, 0, 1)):
            with self.subTest(tag=tag):
                tagged, _ = self.store.decode(self.add("fallback", self.rgb, tag, self.p3))
                np.testing.assert_array_equal(tagged, expected)

    def test_p3_tag_preserves_alpha_during_reference_decoding(self):
        rgba = self.rgb.convert("RGBA")
        rgba.putpixel((3, 2), (220, 31, 226, 0))
        rgba.putpixel((8, 8), (30, 40, 100, 128))
        classic = self.add("reference-icc", rgba, icc=self.p3)
        compact = self.add("reference-cicp", rgba, (12, 13, 0, 1))
        expected, original, before = self.store.decode_reference(classic)
        result, rgb, after = self.store.decode_reference(compact)
        self.assertTrue(before["reference_alpha_weighted"])
        self.assertTrue(after["reference_alpha_weighted"])
        np.testing.assert_array_equal(rgb, original)
        np.testing.assert_array_equal(result, expected)

    def test_linear_cicp_decodes_bt709_primaries_before_the_fallback_profile(self):
        expected = np.asarray(Image.new("RGB", self.rgb.size, (137, 188, 225)))
        samples = Image.new("RGB", self.rgb.size, (64, 128, 192))
        for name, profile in (("only", None), ("with-p3-fallback", self.p3)):
            with self.subTest(name=name):
                tagged = self.add(name, samples, (1, 8, 0, 1), profile)
                rgb, details = self.store.decode(tagged)
                np.testing.assert_array_equal(rgb, expected)
                self.assertEqual(details["spatial_color_preparation"]["source_profile"], "linear BT.709 RGB")

    def test_linear_cicp_keeps_reference_alpha_weighting(self):
        raw = Image.new("RGBA", self.rgb.size, (64, 128, 192, 255))
        srgb = Image.new("RGBA", raw.size, (137, 188, 225, 255))
        for image in (raw, srgb):
            for xy, alpha in (((1, 3), 0), ((5, 8), 90)):
                image.putpixel(xy, (*image.getpixel(xy)[:3], alpha))
        linear = self.add("tagged-linear-alpha", raw, (1, 8, 0, 1))
        standard = self.add("standard-alpha", srgb)
        out, rgb, details = self.store.decode_reference(linear)
        expected, expected_rgb, _ = self.store.decode_reference(standard)
        self.assertTrue(details["reference_alpha_weighted"])
        np.testing.assert_array_equal(rgb, expected_rgb)
        np.testing.assert_array_equal(out, expected)


    def test_linear_png_to_srgb_with_known_or_default_primaries(self):
        linear = Image.new("RGB", (28, 24), (64, 128, 192))
        for name, chromaticity in (("explicit", SRGB_PRIMARIES), ("default", None)):
            with self.subTest(name=name):
                asset = self.add(name, linear, gamma=100000, chromaticity=chromaticity)
                rgb, details = self.store.decode(asset)
                np.testing.assert_array_equal(rgb, np.asarray(Image.new("RGB", linear.size, (137, 188, 225))))
                self.assertEqual(details["spatial_color_preparation"]["policy"], "PNG linear RGB to sRGB")

    def test_linear_gamma_cannot_override_other_color_declarations(self):
        icc_result, _ = self.store.decode(self.add("plain-p3", self.rgb, icc=self.p3))
        for name, options, expected in (
            ("icc", {"icc": self.p3}, icc_result),
            ("cicp", {"tag": (12, 13, 0, 1)}, icc_result),
            ("srgb", {"standard_srgb": True}, np.asarray(self.rgb)),
            ("unknown-primaries", {"chromaticity": P3_PRIMARIES}, np.asarray(self.rgb)),
        ):
            with self.subTest(name=name):
                rendered, _ = self.store.decode(self.add("fallback-" + name, self.rgb, gamma=100000, **options))
                np.testing.assert_array_equal(rendered, expected)

    def test_other_legacy_gamma_values_keep_current_decoding(self):
        asset = self.add("nonlinear", self.rgb, gamma=45455, chromaticity=SRGB_PRIMARIES)
        rgb, _ = self.store.decode(asset)
        np.testing.assert_array_equal(rgb, np.asarray(self.rgb))

    def test_linear_gamma_preserves_alpha_weighting_on_reference(self):
        linear = Image.new("RGBA", (28, 24), (64, 128, 192, 255))
        encoded = Image.new("RGBA", linear.size, (137, 188, 225, 255))
        for image in (linear, encoded):
            for x, y, alpha in ((2, 4, 0), (9, 7, 82)):
                image.putpixel((x, y), (*image.getpixel((x, y))[:3], alpha))
        raw = self.add("linear-alpha", linear, gamma=100000, chromaticity=SRGB_PRIMARIES)
        standard = self.add("srgb-alpha", encoded)
        linear_samples, _, linear_info = self.store.decode_reference(raw)
        encoded_samples, _, encoded_info = self.store.decode_reference(standard)
        self.assertTrue(linear_info["reference_alpha_weighted"])
        self.assertTrue(encoded_info["reference_alpha_weighted"])
        np.testing.assert_array_equal(linear_samples, encoded_samples)
