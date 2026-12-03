"""Opt-in spatial workbench using reference color counts before resizing."""

from hashlib import sha256
from pathlib import Path
from time import perf_counter

import torch

from spatial_render import PreparedSpatial, SpatialEngine, validate_rgb
from spatial_workbench import make_spatial_workbench
from training_checks import finite_output


PIXELS_PER_BATCH = 128 * 1024


def raw_reference_histogram(engine, rgb):
    validate_rgb(rgb)
    pixels = rgb.reshape(-1, 3)
    counts = torch.zeros((1, 3, 128), dtype=torch.int64, device=engine.device)
    encode = engine.api["srgb_to_ycbcr"]
    histogram = engine.api["batch_histogram_1D"]
    for start in range(0, len(pixels), PIXELS_PER_BATCH):
        tile = pixels[start:start+PIXELS_PER_BATCH].reshape(1, -1, 3)
        colors = encode(engine.tensor(tile))
        counts += histogram(colors, density=False).to(torch.int64)
    return counts.float() / len(pixels)


class NativeReferencePixelsEngine(SpatialEngine):
    @torch.inference_mode()
    def prepare(self, target, reference):
        started = perf_counter()
        content = self.analysis(target)
        encode = self.api["srgb_to_ycbcr"]
        target_histogram = self.api["batch_histogram_1D"](encode(content))
        reference_histogram = raw_reference_histogram(self, reference)
        target_features = self.api["TF"].resize(content, (64, 64), antialias=True)
        combined = torch.cat((target_histogram, reference_histogram), dim=1)
        grid = self.api["lowpass"](self.model.apply_grid(target_features, combined))
        finite_output(grid, (1, 13, 8, 16, 16))
        torch.cuda.synchronize(self.device)
        return PreparedSpatial(self, grid.detach().clone(), {
            "analysis_seconds": perf_counter() - started,
            "analysis_size": [256, 256],
            "original_dimensions": [target.shape[1], target.shape[0]],
            "checkpoint_sha256": self.checkpoint_sha,
            "reference_histogram_pixels": reference.shape[0] * reference.shape[1],
        })


def native_pixels_workbench(root):
    engine = NativeReferencePixelsEngine("multiref-v1")
    server = make_spatial_workbench(root, engine=engine, enhanced=True)
    contents = Path(__file__).read_bytes()
    server.store.engine_tag = sha256(server.store.engine_tag.encode("ascii") + contents).hexdigest()
    return server
