import os
from types import SimpleNamespace
import time
import unittest
from unittest.mock import patch

import numpy as np
import torch

from aligned_spatial import PreparedAligned
from course_lookup import VideoLookup, PreparedLookup, compile_accelerated, compile_table
from reference_color_app.contracts import Mapping


class LookupTest(unittest.TestCase):
    def setUp(self):
        self.rng = np.random.default_rng(992)
        self.grid = self.rng.random((64, 64, 64, 3), dtype=np.float32)
        self.device = torch.device("cuda" if torch.cuda.is_available() else "cpu")
        self.prepared = PreparedAligned(SimpleNamespace(device=self.device), None, {},
                                       Mapping(np.stack([self.grid, self.grid]), {}))

    def test_bypass_other_modes_and_small_jobs(self):
        owner = VideoLookup()
        self.assertIsNone(owner.get(None, 1e8))
        self.assertIs(owner.get(self.prepared, 1000), self.prepared)
        class DifferentFixed(PreparedAligned):
            pass
        other = DifferentFixed(None, None, {}, None)
        self.assertIs(owner.get(other, 1e8), other)

    def test_estimated_response_preserves_exact_bytes(self):
        from course_final_store import PreparedTone
        g = np.linspace(0, 1, 17)
        knots = np.stack([g**.75, g, g**1.2, g*.35+.9], axis=1)
        curve = PreparedTone(self.prepared.engine, dict(method="curve", knots=knots.tolist()))
        lookup = VideoLookup()
        self.assertIs(lookup.get(curve, 1000), curve)
        cached = lookup.get(curve, 100_000_000)
        self.assertIsInstance(cached, PreparedLookup)
        test = self.rng.integers(0, 256, (787, 337, 3), dtype=np.uint8)
        np.testing.assert_array_equal(cached.apply(test), curve.apply(test))
        cast = PreparedTone(self.prepared.engine, dict(method="cast", shift=[5,0,-3]))
        self.assertIs(lookup.get(cast, 100_000_000), cast)

    def test_cache_invalidates_and_survives_insufficient_memory(self):
        video = VideoLookup()
        self.prepared.engine.device = torch.device("cpu")
        dummy = np.zeros((1, 3), dtype=np.uint8)
        with patch("course_lookup.compile_table", return_value=dummy) as build:
            self.assertIsInstance(video.get(self.prepared, 20_000_000), PreparedLookup)
            self.assertIs(video.get(self.prepared, 500).table, dummy)
            build.assert_called_once()
            other = PreparedAligned(self.prepared.engine, None, {}, Mapping(self.prepared.mapping.layers*.9, {}))
            build.side_effect = MemoryError()
            self.assertIs(video.get(other, 20_000_000), other)
            self.assertEqual(build.call_count, 2)

    def test_black_white_ramp_random_and_fractional_strength(self):
        table = VideoLookup().get(self.prepared, 20_000_000)
        self.assertIsInstance(table, PreparedLookup)
        pixels = self.rng.integers(0, 256, (255, 256, 3), dtype=np.uint8)
        pixels[0] = np.arange(256)[:, None]
        for strength in (0., .37, 1.):
            np.testing.assert_array_equal(table.apply(pixels, strength, 19), self.prepared.apply(pixels, strength))

    def test_gpu_memory_fallback_retries_on_cpu_without_changing_rgb(self):
        clip = self.rng.integers(0, 256, (64, 118, 3), dtype=np.uint8)
        table = np.broadcast_to(np.array([[9, 33, 250]], np.uint8), (256**3, 3))
        prepared = PreparedLookup(self.prepared, table)
        prepared.accelerate = True
        prepared.gpu_table = object()
        with patch.object(prepared, "_gather", side_effect=torch.cuda.OutOfMemoryError()) as gather:
            for _ in range(2):
                np.testing.assert_array_equal(prepared.apply(clip), np.broadcast_to(table[0], clip.shape))
            gather.assert_called_once()
        self.assertIsNone(prepared.gpu_table)
        self.assertFalse(prepared.accelerate)
        self.assertIn("fallback", prepared.lookup_device)

    @unittest.skipUnless(os.environ.get("YINGSE_EXHAUSTIVE"), "optional exhaustive interpolation test")
    def test_every_rgb8_triplet(self):
        for builder in [compile_table] + ([lambda c: compile_accelerated(c, self.device)]
                                           if self.device.type == "cuda" else []):
            start = time.perf_counter()
            table = PreparedLookup(self.prepared, builder(self.grid))
            print("construction in seconds", round(time.perf_counter()-start, 3), flush=True)
            for block in range(32):
                index = np.arange(block*524288, (block+1)*524288, dtype=np.int32)
                pixels = np.stack([index>>16, index>>8, index], axis=-1).astype(np.uint8).reshape(-1, 1024, 3)
                np.testing.assert_array_equal(self.prepared.apply(pixels), table.apply(pixels))


if __name__ == "__main__":
    unittest.main()
