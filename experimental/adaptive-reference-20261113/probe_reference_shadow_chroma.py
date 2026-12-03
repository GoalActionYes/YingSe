"""Opt-in workbench factory for the fixed shadow-chroma screen."""
from hashlib import sha256
from pathlib import Path
import time

import torch

from region_histogram import weighted_histogram
from spatial_render import PreparedSpatial, SpatialEngine
from spatial_workbench import make_spatial_workbench
from training_checks import finite_output


def reference_histogram(engine, ycbcr):
    ordinary = engine.api["batch_histogram_1D"](ycbcr)
    weight = ((ycbcr[:, :1] * 255).round() - 8).clamp(0, 32) / 32
    mass = float(weight.mean())
    if mass < .10 or mass == 1:
        return ordinary, mass
    chroma = weighted_histogram(ycbcr, weight)[:, 1:]
    return torch.cat((ordinary[:, :1], chroma), dim=1), mass


class ShadowChromaEngine(SpatialEngine):
    @torch.inference_mode()
    def prepare(self, target, reference):
        start = time.perf_counter()
        content = self.analysis(target)
        guide = self.analysis(reference)
        convert = self.api["srgb_to_ycbcr"]
        target_hist = self.api["batch_histogram_1D"](convert(content))
        reference_hist, mass = reference_histogram(self, convert(guide))
        low = self.api["TF"].resize(content, (64, 64), antialias=True)
        grid = self.api["lowpass"](self.model.apply_grid(low, torch.cat((target_hist, reference_hist), dim=1)))
        finite_output(grid, (1, 13, 8, 16, 16))
        torch.cuda.synchronize(self.device)
        return PreparedSpatial(self, grid.detach().clone(), {
            "analysis_seconds": time.perf_counter() - start,
            "analysis_size": [256, 256],
            "original_dimensions": [target.shape[1], target.shape[0]],
            "checkpoint_sha256": self.checkpoint_sha,
            "shadow_chroma_weight_mass": mass,
            "shadow_chroma_weighting": .10 <= mass < 1,
        })


def shadow_chroma_workbench(root):
    engine = ShadowChromaEngine("multiref-v1")
    server = make_spatial_workbench(root, engine=engine, enhanced=True)
    sources = Path(__file__).read_bytes() + Path(__file__).with_name("region_histogram.py").read_bytes()
    server.store.engine_tag = sha256(server.store.engine_tag.encode("ascii") + sources).hexdigest()
    return server
