"""PNG cICP keeps the same working RGB as the equivalent ICC declaration."""

import tempfile
import unittest
from pathlib import Path

import numpy as np
from PIL import Image, ImageCms, PngImagePlugin

from spatial_store import SpatialStore
from test_spatial_store import FakeEngine


class PngCicpTests(unittest.TestCase):
    def setUp(self):
        directory = tempfile.TemporaryDirectory()
        self.addCleanup(directory.cleanup)
        self.root = Path(directory.name)
        self.store = SpatialStore(self.root / "data", FakeEngine(), identity_tag="png-cicp-test")
        self.rgb = Image.new("RGB", (28, 24), (170, 65, 88))
        self.p3 = Path(__file__).with_name("DisplayP3-v4.icc").read_bytes()
        self.srgb = ImageCms.ImageCmsProfile(ImageCms.createProfile("sRGB")).tobytes()

    def add(self, filename, image, tag=None, icc=None):
        pnginfo = PngImagePlugin.PngInfo()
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
        for tag in ((12, 13, 0, 0), (9, 16, 0, 1), (12, 13, 0)):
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
