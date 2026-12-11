"""Research photo candidate that shares only the warm-axis grid bias across XY."""

from hashlib import sha256
import json
from pathlib import Path
import sys
from time import monotonic

import numpy as np
import torch

from probe_gros_local_editor_channel import serving
from probe_local_tint_postprocess import ROIS, STATES, differences, digest, rgb, roi
from probe_warmth_development_workbench import Case, Picture, export_cases, record_routes
from spatial_render import PreparedSpatial, SpatialEngine
from spatial_workbench import make_spatial_workbench


def shared_warm_bias(grid):
    """Flatten only R-B of the affine bias within each original guide plane."""
    alpha = grid[:, 12:13]
    bias = grid[:, 9:12] / alpha
    warmth = bias[:, :1] - bias[:, 2:3]
    center = (warmth * alpha).sum((-1, -2), keepdim=True) / alpha.sum((-1, -2), keepdim=True)
    axis = grid.new_tensor([1., 0., -1.]) - (.2126 - .0722)
    adjustment = (center - warmth) * .5 * axis.view(1, 3, 1, 1, 1)
    candidate = grid.clone()
    candidate[:, 9:12] += adjustment * alpha
    final = candidate[:, 9:12] / alpha
    luma = grid.new_tensor([.2126, .7152, .0722]).view(1, 3, 1, 1, 1)
    assert (((final - bias) * luma).sum(1).abs().amax() < 1e-6).item()
    assert ((final[:, :1] - final[:, 2:3] - center).abs().amax() < 1e-6).item()
    return candidate


class SharedWarmBias(SpatialEngine):
    @torch.inference_mode()
    def prepare(self, target, reference):
        base = super().prepare(target, reference)
        return PreparedSpatial(self, shared_warm_bias(base.grid), base.diagnostics)


def candidate_workbench(root):
    engine = SharedWarmBias("multiref-v1")
    server = make_spatial_workbench(root, engine=engine, enhanced=True)
    identity = f"{server.store.engine_tag}:{digest(Path(__file__))}:shared-warm-bias"
    server.store.engine_tag = sha256(identity.encode("ascii")).hexdigest()
    return server


def pass_gate(scores):
    without_regression = all(
        scores[name]["after"][state]["mae"] <= scores[name]["before"][state]["mae"] + .3
        for name in scores for state in STATES
    )
    adequate_warmth = all(row["after"]["warmth_delta"] >= .75 * row["expected_delta"]
                          for row in scores.values())
    actual_benefit = any(row["before"]["warm"]["mae"] - row["after"]["warm"]["mae"] > .5
                         for row in scores.values())
    return dict(can_replace=without_regression and adequate_warmth and actual_benefit,
                without_regression=without_regression, adequate_warmth=adequate_warmth,
                actual_benefit=actual_benefit)


def run(previous, trace, out, *, factory=candidate_workbench):
    started = monotonic()
    out.mkdir()
    receipt = json.loads((trace / "stage-trace.json").read_text(encoding="utf8"))
    paths = {k: previous / f"reference-{k}.png" for k in STATES}
    source_path = previous / "target.png"
    for path in (source_path, *paths.values()):
        if digest(path) != receipt["inputs"][path.name]:
            raise ValueError(f"Frozen input changed: {path.name}")
    source = Picture(source_path, digest(source_path))
    case = Case(source, {key: Picture(path, digest(path)) for key, path in paths.items()}, {})
    with serving(factory(out / "session")) as server:
        assert server.store.engine.checkpoint_sha == receipt["model"]["base"]["checkpoint"]
        exported = export_cases(server, out, {"portrait": case})
        record_routes(out / "session", exported)

    identity = out / f"identity-{source.sha256}.png"
    original = rgb(source.path)
    assert np.array_equal(rgb(identity), original)
    archives = {key: trace / f"13-{key}.png" for key in STATES}
    for role, path in archives.items():
        assert digest(path) == receipt["baseline_png"][role]
    (out/"renders-before-scoring.json").write_text(json.dumps(exported, indent=2)+"\n",encoding="utf8")
    for arm in exported["outputs"]["portrait"].values():
        assert arm["analysis"]["method"] == "grid"

    expected = rgb(previous / "run-b/expected.png")
    arms = {"before": {key: rgb(path) for key, path in archives.items()},
            "after": {key: rgb(out / f"cases/portrait/{key}.png") for key in STATES}}
    scores = {}
    for region, box in ROIS.items():
        baseline = roi(original, box)
        wanted = roi(expected, box)
        regions = {"expected_delta": differences(wanted, baseline)["warmth"]}
        for stage, pictures in arms.items():
            plain, warm = (roi(pictures[key], box) for key in STATES)
            regions[stage] = {"base": differences(plain, baseline),
                              "warm": differences(warm, wanted),
                              "warmth_delta": differences(warm, plain)["warmth"]}
        scores[region] = regions
    result = {"scores": scores, "gate": pass_gate(scores), "output": exported}
    (out/"results.json").write_text(json.dumps(result,ensure_ascii=False,indent=2)+"\n",encoding="utf8")
    print(json.dumps({"scores": scores, "gate": result["gate"]}, ensure_ascii=False, indent=2))
    print(f"Elapsed: {monotonic()-started:.2f}s")


if __name__ == "__main__":
    torch.set_num_threads(4)
    run(*(Path(value) for value in sys.argv[1:]))
