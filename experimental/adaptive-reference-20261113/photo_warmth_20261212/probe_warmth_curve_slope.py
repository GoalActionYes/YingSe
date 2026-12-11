"""Use a common output-curve slope only for the predicted warm-axis change."""

from hashlib import sha256
from pathlib import Path
import sys

import torch

from probe_local_tint_postprocess import digest
from probe_shared_warm_bias import run
from spatial_render import SpatialEngine
from spatial_workbench import make_spatial_workbench


def wrap_warmth_curve(model):
    ordinary = model.apply_coeffs

    def apply(coefficients, source):
        normal = ordinary(coefficients, source)
        bands, alpha = coefficients[:, :12], coefficients[:, 12:]
        values = (bands / alpha).flatten(2).permute(0, 2, 1)
        matrices = values[..., :9].reshape(-1, 3, 3)
        bias = values[..., 9:].reshape(-1, 3)
        features = model.pre_guide((source - .5) * 2)
        rows = features.movedim(1,-1).reshape(-1,3)
        internal = (torch.bmm(matrices,rows[...,None]).squeeze(-1) + bias).clamp(-1,1)
        delta = (internal - (2*rows-1)).reshape(source.shape[0],*source.shape[2:],3).movedim(-1,1)
        endpoint = source.new_tensor([-1.,1.]).reshape(1,1,1,2).expand(1,3,1,2)
        curve = model.post_guide(endpoint)
        slope = (curve[...,1] - curve[...,0]).mean() * .5
        desired = source[:, :1] - source[:, 2:3] + slope*(delta[:, :1]-delta[:, 2:3])
        old = normal[:, :1] - normal[:, 2:3]
        axis = source.new_tensor([1.,0.,-1.]) - (.2126-.0722)
        change = (desired-old) * .5 * axis.view(1,3,1,1)
        extent = torch.where(change > 0, (1-normal) / change.clamp_min(1e-8),
                             torch.where(change < 0, normal / (-change).clamp_min(1e-8),
                                         torch.ones_like(change)))
        result = normal + extent.amin(dim=1,keepdim=True).clamp(0,1) * change
        return result

    return apply


def candidate_workbench(directory):
    engine = SpatialEngine("multiref-v1")
    engine.model.apply_coeffs = wrap_warmth_curve(engine.model)
    server = make_spatial_workbench(directory,engine=engine,enhanced=True)
    identity = f"{server.store.engine_tag}:{digest(Path(__file__))}:common-warm-slope"
    server.store.engine_tag = sha256(identity.encode("ascii")).hexdigest()
    return server


if __name__ == "__main__":
    torch.set_num_threads(4)
    run(*(Path(arg) for arg in sys.argv[1:]), factory=candidate_workbench)
