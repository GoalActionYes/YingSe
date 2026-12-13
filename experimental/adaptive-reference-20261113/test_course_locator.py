import subprocess
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

import numpy as np
from PIL import Image

from reference_color_app import media
from course_locator import locate, _rank, _seek
from spatial_video_color import ConsistentVideoColorStore


class FrameSearch(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.work = tempfile.TemporaryDirectory()
        cls.path = Path(cls.work.name) / "motion.mkv"
        cls.store = object.__new__(ConsistentVideoColorStore)
        rng = np.random.default_rng(42)
        cls.samples = rng.integers(10, 231, (23, 96, 160, 3), dtype=np.uint8)
        subprocess.run([str(media.ffmpeg_path()), "-loglevel", "error", "-nostdin", "-f", "rawvideo",
                        "-pixel_format", "rgb24", "-s", "160x96", "-r", "24000/1001", "-i", "-",
                        "-c:v", "ffv1", "-pix_fmt", "bgr0", str(cls.path)],
                       input=cls.samples.tobytes(), check=True)
        cls.video = dict(kind="video", path=str(cls.path))

    @classmethod
    def tearDownClass(cls):
        cls.work.cleanup()

    def reference(self, pixels):
        path = self.path.parent / "ref.png"
        Image.fromarray(pixels).save(path)
        return dict(kind="image", path=str(path), metadata=media.probe_media(path))

    def test_finds_first_middle_and_last_without_using_a_fixed_rate(self):
        for k in (0, 7, 22):
            with self.subTest(index=k):
                ref = self.reference(self.samples[k] + np.array([14, 5, 0], dtype=np.uint8))
                result = locate(self.store, self.video, ref, .2)
                self.assertTrue(result["matched"], result)
                self.assertEqual(result["examined"], 23)
                self.assertAlmostEqual(result["pts"], k*1001/24000, delta=.001)
                self.assertLess(result["holdout_mae"], .5)

    def test_same_structure_with_local_color_patch_must_not_pass(self):
        image = self.samples[3].copy()
        image[32:48, 32:48] = (255, 0, 0)
        result = locate(self.store, self.video, self.reference(image), .2)
        self.assertGreaterEqual(result["checked"], 1)
        self.assertFalse(result["matched"])
        self.assertEqual(result["seconds"], .2)

    def test_unrelated_and_flat_and_timeout_are_safe(self):
        ref = self.reference(self.samples[9][:, ::-1])
        self.assertFalse(locate(self.store, self.video, ref)["matched"])
        with patch("course_locator._preview_frames", side_effect=subprocess.TimeoutExpired("ffmpeg", 17)):
            self.assertEqual(locate(self.store, self.video, ref)["status"], "scan_unavailable")
        flat = self.reference(np.full_like(self.samples[9], 60))
        self.assertEqual(locate(self.store, self.video, flat)["status"], "flat")
        with self.assertRaises(ValueError):
            locate(self.store, self.video, ref, 3.)

    def test_window_tracks_cursor_and_preserves_fallback(self):
        ref = self.reference(self.samples[0])
        with patch("course_locator.media.probe_media", return_value={"duration_seconds": 200}), \
             patch("course_locator._preview_frames", return_value=(np.zeros((2, 64, 96), np.uint8),
                                                                    np.array([82., 83.]))) as scan, \
             patch.object(self.store, "video_color_filter", return_value=None):
            result = locate(self.store, self.video, ref, 112.)
            self.assertEqual(scan.call_args.args[-2:], (82., 60))
            self.assertTrue(result["limited"])
            self.assertEqual(result["seconds"], 112.)

    def test_flat_frames_cannot_outrank_nonflat_frames(self):
        x = np.zeros((98, 64, 96), np.uint8)
        x[97, :, 10:50] = 128
        scores = _rank(x, x[-1])
        self.assertEqual(int(scores.argmax()), 97)
        self.assertTrue(np.isfinite(scores).all())
        self.assertLess(_seek(1.04167), 1.04166667)


if __name__ == "__main__":
    unittest.main()
