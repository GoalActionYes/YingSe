"""Opt-in workbench that ignores RGB endpoints in reference analysis."""
from hashlib import sha256
from pathlib import Path
from time import perf_counter

import torch

from spatial_render import PreparedSpatial, SpatialEngine
from spatial_workbench import make_spatial_workbench
from training_checks import finite_output


def reference_histogram(engine, rgb):
    encode = engine.api["srgb_to_ycbcr"]
    histogram = engine.api["batch_histogram_1D"]
    valid = ((rgb > 0) & (rgb < 1)).all(dim=1)[0]
    count = int(valid.sum())
    if 0 < count < valid.numel():
        rgb = rgb[:, :, valid].unsqueeze(2)
    return histogram(encode(rgb)), count


class ReferenceInteriorEngine(SpatialEngine):
    @torch.inference_mode()
    def prepare(self, target, reference):
        started = perf_counter()
        content = self.analysis(target)
        guide = self.analysis(reference)
        encode = self.api["srgb_to_ycbcr"]
        target_histogram = self.api["batch_histogram_1D"](encode(content))
        reference_counts, valid_pixels = reference_histogram(self, guide)
        low = self.api["TF"].resize(content, (64, 64), antialias=True)
        combined = torch.cat((target_histogram, reference_counts), dim=1)
        grid = self.api["lowpass"](self.model.apply_grid(low, combined))
        finite_output(grid, (1, 13, 8, 16, 16))
        torch.cuda.synchronize(self.device)
        return PreparedSpatial(self, grid.detach().clone(), {
            "analysis_seconds": perf_counter() - started,
            "analysis_size": [256, 256],
            "original_dimensions": [target.shape[1], target.shape[0]],
            "checkpoint_sha256": self.checkpoint_sha,
            "reference_interior_pixels": valid_pixels,
        })


def reference_interior_workbench(root):
    engine = ReferenceInteriorEngine("multiref-v1")
    server = make_spatial_workbench(root, engine=engine, enhanced=True)
    script = Path(__file__).read_bytes()
    server.store.engine_tag = sha256(server.store.engine_tag.encode("ascii") + script).hexdigest()
    return server
