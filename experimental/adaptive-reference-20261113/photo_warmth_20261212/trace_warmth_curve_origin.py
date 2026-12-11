"""Separate RGB-dependent affine change from the output curve's operating point."""

from itertools import product
import json
from pathlib import Path
import sys

import torch

from probe_local_tint_postprocess import STATES, digest, rgb
from spatial_render import SpatialEngine
from trace_warmth_mapping import (
    SAMPLE_SIZE, chosen, coefficients, factorial_contributions, reference_histograms,
    regions, shaped, split_coefficients, summarize,
)


@torch.inference_mode()
def trace(trial, attribution, destination):
    receipt = json.loads((attribution/"mapping-attribution.json").read_text(encoding="utf8"))
    registered = json.loads((trial/"inputs.json").read_text(encoding="utf8"))["prepared"]
    for name, expected in registered.items():
        assert digest(trial/name) == expected
    engine = SpatialEngine("multiref-v1")
    model = engine.model
    source = rgb(trial/"target.png")
    inputs = {state: rgb(trial/f"reference-{state}.png") for state in STATES}
    grids, _ = reference_histograms(engine, source, inputs)
    pools = regions(engine, source)

    def read(sample, origin):
        a, b = [split_coefficients(coefficients(grids[state,state], sample["xy"], sample["guide"]))
                for state in STATES]
        feature = lambda value: model.pre_guide((shaped(value, engine.device)-.5)*2)[0,:,0].T
        multiply = lambda matrix, values: torch.bmm(matrix, values[..., None]).squeeze(-1)
        internal = multiply(a[0], feature(origin)) + a[1]
        d = multiply(b[0] - a[0], feature(sample["rgb"])) + (b[1] - a[1])

        def curve(data):
            return model.post_guide(data.clamp(-1,1).T[None,:,None,:])[0,:,0].T

        return summarize(curve(internal), curve(internal+d))

    results = {}
    for name in ("左脸颊","右脸颊"):
        rows = []
        for replica in (0,101):
            cells = {}
            for args in product((0,1), repeat=4):
                axes = ("xy","guide","rgb","curve_origin")
                if len(set(args)) == 1:
                    actual = pools[(name,"浅墙")[args[0]]]
                    stats = read(actual, actual["rgb"])
                    real = receipt["regions"][(name,"浅墙")[args[0]]]["warmth"]["warmth"]
                    assert abs(stats["warmth"]-real) < 2e-5
                else:
                    sample = {}
                    for position, key in enumerate(axes):
                        pool = pools[(name,"浅墙")[args[position]]]
                        sample[key] = chosen(pool,SAMPLE_SIZE,(position+1)*(replica+31))[
                            "rgb" if key=="curve_origin" else key
                        ]
                    stats = read(sample, sample["curve_origin"])
                cells[args] = stats["warmth"]
            rows.append(factorial_contributions(cells, ("xy", "guide", "mix_rgb", "curve_origin")))
        results[name] = rows
    destination.write_text(json.dumps(results,ensure_ascii=False,indent=2)+"\n",encoding="utf8")
    print(json.dumps(results,ensure_ascii=False,indent=2))


if __name__ == "__main__":
    torch.set_num_threads(4)
    trace(*(Path(p) for p in sys.argv[1:]))
