"""Small deterministic fixtures; no model weights or personal images required."""
import unittest

import numpy as np

import course_tone
from course_tone.guard import bars, palette, protect, reconcile, spatial_grade


def spectrum():
    u = np.arange(256, dtype=float)
    values = np.stack([np.interp(u, [0, 128, 255], channel)
                       for channel in ((8, 210, 255), (2, 107, 241), (0, 31, 184))], axis=1)
    return np.tile(values.astype(np.uint8), (64, 1, 1))


class GuardTest(unittest.TestCase):
    def test_matte_never_changes_the_content(self):
        # A gradual near-black left edge cannot establish an exact boundary.
        dark = np.pad(spectrum(), ((6, 6), (13, 13), (0, 0)))
        self.assertEqual(bars(dark), (6, 6, 0, 0))
        x = np.pad(spectrum()[:, 18:], ((6, 6), (13, 13), (0, 0)))
        y = np.full_like(x, 145)
        self.assertEqual(bars(x), (6, 6, 13, 13))
        expected = x.copy()
        expected[6:-6, 13:-13] = 145
        np.testing.assert_array_equal(protect(x, y), expected)
        x[0, 0] = 3
        np.testing.assert_array_equal(protect(x, y)[0, 0], x[0, 0])

    def test_dark_or_one_sided_content_is_not_a_matte(self):
        for x in (np.zeros_like(spectrum()), spectrum(), spectrum()//16,
                  np.pad(spectrum(), ((6, 0), (0, 0), (0, 0))),
                  np.pad(spectrum(), ((6, 10), (0, 0), (0, 0)))):
            self.assertEqual(bars(x), (0, 0, 0, 0))
            y = np.full_like(x, 80)
            self.assertIs(protect(x, y), y)

    def test_rejects_single_band_mixed_neutral_and_cast(self):
        warm = spectrum()
        for x in (warm[:, 80:150], warm//8, np.full_like(warm, 140),
                  np.vstack([warm, warm[:, :, ::-1]]), warm[:, :, [1, 0, 2]]):
            self.assertIsNone(palette(x))
        cast = dict(method="cast", shift=[1, 0, 1])
        self.assertIs(reconcile(cast, warm), cast)

    def test_both_directions_and_residual(self):
        base = dict(method="curve", knots=np.zeros((17, 4)).tolist())
        x = np.full((64, 80, 3), 123, np.uint8)
        local = np.full_like(x, 231)
        self.assertIs(spatial_grade(x, local, None), local)
        for sign, ref in ((1, spectrum()), (-1, spectrum()[:, :, ::-1])):
            key = reconcile(base, ref)
            self.assertTrue(key["shared_palette"])
            y = course_tone.apply(x, key)
            self.assertGreater(sign * (int(y[0,0,0]) - int(y[0,0,2])), 50)
            expected = (local.astype(int) + y + 1)//2
            np.testing.assert_array_equal(spatial_grade(x, local, key), expected)
        self.assertNotIn("shared_palette", base)
