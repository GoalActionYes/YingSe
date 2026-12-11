"""Attribute a measured 13-series warmth difference with frozen two-photo diagnostics."""

from itertools import combinations, product
import json
from math import factorial
from pathlib import Path
import sys
from time import monotonic

import numpy as np
import torch
import torch.nn.functional as F

from probe_local_tint_postprocess import ROIS, STATES, digest, rgb
from spatial_render import SpatialEngine, coordinates

STAGE_AXES = ("xy", "guide", "rgb")
SAMPLE_SIZE = 4096


def shaped(values, device):
    return torch.as_tensor(values, device=device).T[None, :, None, :]


def coefficients(grid, xy, guide):
    sample = torch.cat((xy, guide), dim=-1)[None, None, None].clamp(-1, 1)
    return F.grid_sample(grid, sample, align_corners=False, padding_mode="border").squeeze(2)


def split_coefficients(coeff):
    values = (coeff[:, :12] / coeff[:, 12:]).flatten(2).permute(0, 2, 1)
    return values[0, :, :9].reshape(-1, 3, 3), values[0, :, 9:]


def float_render(model, matrix, bias, features):
    raw = torch.bmm(matrix, features[..., None]).squeeze(-1) + bias
    output = model.post_guide(raw.clamp(-1, 1).T[None, :, None, :])[0, :, 0].T
    return output, raw


def summarize(a, b):
    change = (b - a) * (255 * .8)
    return {
        "warmth": (change[:, 0] - change[:, 2]).mean().item(),
        "rgb": change.mean(dim=0).tolist(),
    }


def factorial_contributions(cells, names):
    parts = {}
    for i, name in enumerate(names):
        other = [j for j in range(len(names)) if j != i]
        effects = []
        for length in range(len(other) + 1):
            for cols in combinations(other, length):
                before = tuple(1 if j in cols else 0 for j in range(len(names)))
                after = tuple(1 if j == i or j in cols else 0 for j in range(len(names)))
                weight = factorial(length) * factorial(len(names) - length - 1) / factorial(len(names))
                effects.append(weight * (cells[after] - cells[before]))
        parts[name] = sum(effects)
    return parts


def reference_histograms(engine, source, references):
    api = engine.api
    neutral = engine.analysis(source)
    low = api["TF"].resize(neutral, (64, 64), antialias=True)

    def hist(value):
        return api["batch_histogram_1D"](api["srgb_to_ycbcr"](value))

    content = hist(neutral)
    refs = {state: hist(engine.analysis(ref)) for state, ref in references.items()}
    grids = {}
    for luma, chroma in product(STATES, repeat=2):
        ref = torch.cat([refs[luma][:, :1], refs[chroma][:, 1:]], dim=1)
        grid = api["lowpass"](engine.model.apply_grid(low, torch.cat((content, ref), dim=1)))
        grids[luma, chroma] = grid
    changes = ((refs["warm"] - refs["base"]).abs().sum(-1) / 2)[0].tolist()
    return grids, changes


def regions(engine, source):
    image = engine.tensor(source)
    model = engine.model
    guide = (model.sampler.pre_guide(image) * F.softmax(model.sampler.L_weights, dim=1)).sum(1)
    xy = coordinates(source.shape[1], source.shape[0], 0, source.shape[0], guide)[0, 0, ..., :2]
    rgb_values = image[0].permute(1,2,0)
    pools = {}
    for name, (x0,y0,x1,y1) in ROIS.items():
        crop = np.s_[y0:y1, x0:x1]
        pools[name] = {
            "xy": xy[crop].reshape(-1,2),
            "guide": ((guide[0][crop] - .5) * 2).reshape(-1,1),
            "rgb": rgb_values[crop].reshape(-1,3),
        }
    return pools


def chosen(pool, n, offset=0):
    idx = (torch.arange(n, device=pool["rgb"].device) * len(pool["rgb"]) // n + offset) % len(pool["rgb"])
    return {key: values[idx] for key, values in pool.items()}


@torch.inference_mode()
def run(trial, trace, destination):
    started = monotonic()
    destination.mkdir()
    receipt = json.loads((trace / "stage-trace.json").read_text(encoding="utf8"))
    for path, expected in receipt["inputs"].items():
        if digest(trial/path) != expected:
            raise ValueError(f"Frozen input changed: {path}")
    engine = SpatialEngine("multiref-v1")
    assert all(row["checkpoint"] == engine.checkpoint_sha for row in receipt["model"].values())
    source = rgb(trial/"target.png")
    inputs = {state: rgb(trial/f"reference-{state}.png") for state in STATES}
    grids, hist_change = reference_histograms(engine, source, inputs)
    for state in STATES:
        torch.testing.assert_close(grids[state,state], engine.prepare(source, inputs[state]).grid, atol=0, rtol=0)
    pools = regions(engine, source)
    model = engine.model

    def trace_point(sample):
        pixels = shaped(sample["rgb"], engine.device)
        feature = model.pre_guide((pixels-.5)*2)[0,:,0].T
        coeff = {keys: coefficients(grid, sample["xy"],sample["guide"]) for keys, grid in grids.items()}
        exact = {key: model.apply_coeffs(value,pixels)[0,:,0].T for key,value in coeff.items()}
        base, warm = ((state,state) for state in STATES)
        m0, b0 = split_coefficients(coeff[base])
        m1, b1 = split_coefficients(coeff[warm])
        affine = {}
        clipped = {}
        for mat, bias in product((0,1),repeat=2):
            computed, internal = float_render(model, (m0,m1)[mat], (b0,b1)[bias], feature)
            affine[mat,bias] = computed
            clipped[mat,bias] = ((internal < -1) | (internal > 1)).any(-1).sum().item()
        torch.testing.assert_close(exact[base], affine[0,0], atol=2e-6, rtol=0)
        torch.testing.assert_close(exact[warm], affine[1,1], atol=2e-6, rtol=0)
        hist_cells = {bits: summarize(exact[base], exact[STATES[bits[0]],STATES[bits[1]]])["warmth"]
                      for bits in product((0,1),repeat=2)}
        affine_cells = {bits: summarize(affine[0,0], value)["warmth"] for bits,value in affine.items()}
        return {
            "actual": summarize(exact[base], exact[warm]),
            "history": hist_cells,
            "affine": affine_cells,
            "clipped_base_warm": [clipped[0,0],clipped[1,1]],
        }

    actual = {}
    for name,pool in pools.items():
        cell = trace_point(pool)
        previous = receipt["regions"][name]["stages"]["raw_80"]["warmth"]
        assert abs(cell["actual"]["warmth"] - previous) < 1e-4, (name, cell["actual"], previous)
        actual[name] = {
            "pixels": len(pool["rgb"]),
            "rgb_source": (pool["rgb"].mean(0)*255).tolist(),
            "guide_source": (pool["guide"].mean()+1).item()/2,
            "clipped_base_warm": cell["clipped_base_warm"],
            "warmth": cell["actual"],
            "reference_hist_contributions": factorial_contributions(cell["history"], ("luma","chroma")),
            "affine_contributions": factorial_contributions(cell["affine"], ("matrix","bias")),
        }

    mixed = {}
    name_wall = "浅墙"
    for name in ("左脸颊","右脸颊"):
        sweeps = []
        for replica in (0,101):
            cells = {}
            for switches in product((0,1),repeat=3):
                if len(set(switches)) == 1:
                    sample = pools[(name,name_wall)[switches[0]]]
                else:
                    sample = {}
                    for column,key in enumerate(STAGE_AXES):
                        pool = pools[(name,name_wall)[switches[column]]]
                        sample[key] = chosen(pool,SAMPLE_SIZE,(column+1)*(replica+31))[key]
                cells[switches] = trace_point(sample)["actual"]["warmth"]
            parts = factorial_contributions(cells,STAGE_AXES)
            assert abs(sum(parts.values()) - (cells[1,1,1]-cells[0,0,0])) < 1e-5
            sweeps.append({"cells": {"".join(map(str,k)):v for k,v in cells.items()},
                           "wall_minus_cheek": cells[1,1,1]-cells[0,0,0],
                           "contributions": parts})
        mixed[name] = sweeps
    report = {"hist_total_variation":dict(zip(("Y","Cb","Cr"),hist_change)),
              "regions":actual, "mixed":mixed}
    (destination/"mapping-attribution.json").write_text(json.dumps(report,ensure_ascii=False,indent=2)+"\n",encoding="utf8")
    print(json.dumps(report,ensure_ascii=False,indent=2))
    print(f"Elapsed: {monotonic()-started:.2f}s")


if __name__ == "__main__":
    torch.set_num_threads(4)
    run(*(Path(value) for value in sys.argv[1:]))
