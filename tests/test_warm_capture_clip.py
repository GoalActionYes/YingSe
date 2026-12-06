from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch
import sys

import numpy as np

EXPERIMENT = Path(__file__).resolve().parents[1] / "experimental/adaptive-reference-20261113"
sys.path.insert(0, str(EXPERIMENT))
from extract_warm_capture_clip import extract, frame_windows


def receipt():
    return {"outcome": "complete", "elapsedMs": 15000,
            "phases": [{"name": name, "elapsedMs": time} for name, time in
                       (("settling", 0), ("A", 3000), ("B", 7000), ("A2", 11000))]}


class WarmCaptureClipTests(unittest.TestCase):
    def test_uses_observed_warm_start_and_browser_phase_durations(self):
        self.assertEqual(frame_windows(receipt(), 9), {"A": (6, 7, 8), "B": (10, 11, 12), "A2": (14, 15, 16)})
        data = receipt()
        data["phases"][-1]["elapsedMs"] = 11200
        times = frame_windows(data, 9)
        self.assertAlmostEqual(times["B"][1], 11.1)
        self.assertAlmostEqual(times["A2"][1], 15.1)

    def test_rejects_interrupted_or_impossible_receipt(self):
        data = receipt()
        data["outcome"] = "interrupted"
        with self.assertRaisesRegex(ValueError, "complete"):
            frame_windows(data, 9)
        with self.assertRaisesRegex(ValueError, "starts before"):
            frame_windows(receipt(), 1)

    def test_late_frame_and_repeated_images_do_not_produce_ready_triplet(self):
        frame = np.random.default_rng(5).integers(25, 180, (96, 96, 3), dtype=np.uint8)

        def frame_with_pts(source, time):
            index = {0: 0, 7: 0, 11: 1, 15: 0}[time]
            return frame + index, {"actual_frame_pts_seconds": 5 + time, "final_frame_fallback": False}

        with tempfile.TemporaryDirectory() as tmp:
            base = Path(tmp)
            path = base / "input.mp4"
            path.write_bytes(b"test")
            with patch("extract_warm_capture_clip.media.decode_frame", side_effect=frame_with_pts):
                report = extract(path, receipt(), 9, base / "duplicate", [(24, 24), (70, 70)])
                self.assertFalse(report["ready_for_photo_preflight"])
                self.assertIn(["A", "A2"], report["duplicate_images"])
            with patch("extract_warm_capture_clip.media.decode_frame", side_effect=[
                (frame, {"actual_frame_pts_seconds": 5, "final_frame_fallback": False}),
                (frame, {"actual_frame_pts_seconds": 15, "final_frame_fallback": False}),
            ]):
                with self.assertRaisesRegex(ValueError, "stable window"):
                    extract(path, receipt(), 9, base / "late", [(24, 24), (70, 70)])
                self.assertFalse((base / "late").exists())
