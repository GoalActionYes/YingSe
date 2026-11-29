"""Compare exclusive and reusable reference color anchors under the same renderer."""

from argparse import ArgumentParser
from pathlib import Path
from time import monotonic
import os

import numpy as np
from PIL import Image
from scipy.optimize import linear_sum_assignment
import torch
from torch.nn import functional as F

from dense_anchor_model import DenseAnchorModel
from dense_anchors import color_from_anchors
from probe_warmth_development_workbench import (
    CASE_COUNTS,
    CHANNELS,
    STRENGTH,
    checked_json,
    checked_rgb,
    digest,
    input_cases,
    json_to,
    read_manifest,
    score_cases,
)
from probe_target_mirror_chroma import save


BASELINE = "warmth-development-workbench-b"
BASELINE_EXPORTS = "c8ca2e1a495337b5f93348d99e889548fa5731ddc29c3f517d042c4f7c830dea"
ARMS = ("nearest", "partial", "same-support")
GRID = (24, 24)
SUPPORT = .65
RAMP = .20
MACHINE_SECONDS = 480


def assign(scores):
    if scores.ndim != 2 or min(scores.shape) < 1 or not np.isfinite(scores).all():
        raise ValueError("Expected nonempty finite target/reference similarities")
    count, donors = scores.shape
    row = np.arange(count)
    best = scores.argmax(axis=1)
    nearest = np.where(scores[row, best] > SUPPORT, best, -1)
    # A zero-gain dummy is available for every target; real reference columns have unit capacity.
    utility = np.concatenate((scores.astype(np.float64)-SUPPORT, np.zeros((count, count))), axis=1)
    target_rows, chosen = linear_sum_assignment(utility, maximize=True)
    limited = np.full(count, -1, dtype=np.int64)
    valid = chosen < donors
    actual_rows, actual_cols = target_rows[valid], chosen[valid]
    supported = scores[actual_rows, actual_cols] > SUPPORT
    limited[actual_rows[supported]] = actual_cols[supported]
    return nearest, limited


def confidence(similarities, assignment):
    matched = assignment >= 0
    row = np.arange(len(assignment))
    return np.where(matched, np.clip((similarities[row, assignment] - SUPPORT) / RAMP, 0, 1), 0)


def describe(indices, values, weights):
    included = indices >= 0
    counts = np.bincount(indices[included])
    sim = values[np.flatnonzero(included), indices[included]]
    return dict(
        supports=int(included.sum()),
        distinct=int(np.count_nonzero(counts)),
        max_reuse=int(counts.max()) if counts.size else 0,
        mean_similarity=float(sim.mean()) if sim.size else None,
        confidence=float(weights.mean()),
    )


class AnchorRenderer:
    def __init__(self):
        self.model = DenseAnchorModel()
        self.cache = {}

    def describe_image(self, picture, image):
        if picture.sha256 not in self.cache:
            frame = np.asarray(Image.fromarray(image).resize((336, 336), Image.Resampling.BILINEAR))
            feature, means, grid, _ = self.model.extract(frame)
            if grid != GRID:
                raise ValueError("Changed correspondence grid")
            vector = F.normalize(feature, dim=-1).cpu().numpy()
            self.cache[picture.sha256] = vector, means
        return self.cache[picture.sha256]

    @torch.inference_mode()
    def render(self, target, original, reference, style):
        if np.array_equal(original, style):
            return ({name: original.copy() for name in ARMS},
                    {name: dict(identity=True) for name in ARMS})
        first, _ = self.describe_image(target, original)
        second, colors = self.describe_image(reference, style)
        similarity = first @ second.T
        nearest, partial = assign(similarity)
        conf_near, conf_part = (confidence(similarity, values) for values in (nearest, partial))
        same_support = np.where(partial >= 0, nearest, -1)
        matching = {"nearest": (nearest, conf_near), "partial": (partial, conf_part),
                    "same-support": (same_support, conf_part)}
        device = self.model.device
        base = torch.from_numpy(original.copy()).to(device).permute(2, 0, 1)[None].float() / 255
        outputs, rows = {}, {}
        for arm, (indices, weights) in matching.items():
            ids = torch.as_tensor(np.maximum(indices, 0), device=device)
            anchors = colors[ids].T.reshape(1, 3, *GRID)
            alpha = torch.from_numpy(weights.astype(np.float32)).to(device).reshape(1, 1, *GRID)
            output, notes = color_from_anchors(base, anchors, alpha, spatial=True, strength=STRENGTH)
            rgb = np.rint(output[0].permute(1, 2, 0).cpu().numpy()*255).astype(np.uint8)
            outputs[arm] = rgb
            rows[arm] = dict(describe(indices, similarity, weights), render=notes)
        return outputs, rows


def archive_baseline(base, out, cases):
    parent = base / BASELINE
    arm = checked_json(parent / "exports.json", BASELINE_EXPORTS)["13"]
    for key, case in cases.items():
        folder = Path("13") / "cases" / key
        (out / folder).mkdir(parents=True)
        if arm["targets"][key] != case.target.sha256:
            raise ValueError("Frozen 13 target no longer matches")
        for role, row in arm["outputs"][key].items():
            if row["reference"] != case.references[role].sha256:
                raise ValueError("Frozen 13 reference no longer matches")
            path = folder / f"{role}.png"
            os.link(parent / path, out / path)
    for identity in arm["identities"]:
        path = Path("13") / f"identity-{identity}.png"
        os.link(parent / path, out / path)
    return arm


def run(base, out):
    torch.set_num_threads(4)
    torch.backends.cuda.matmul.allow_tf32 = False
    torch.backends.cudnn.allow_tf32 = False
    if STRENGTH != .8:
        raise ValueError("Unexpected strength")
    began = monotonic()
    archives = {name: (base / folder, checked_json(base / folder / "results.json", sha))
                for name, (folder, sha) in CHANNELS.items()}
    manifest = read_manifest()
    cases = input_cases(base, archives, manifest)
    out.mkdir()
    receipts = {"13": archive_baseline(base, out, cases)}
    for arm in ARMS:
        receipts[arm] = dict(targets={name: case.target.sha256 for name, case in cases.items()},
                             identities={}, outputs={})
    renderer = AnchorRenderer()
    readouts = {}
    for key, case in cases.items():
        original = checked_rgb(case.target.path, case.target.sha256)
        for arm in ARMS:
            (out / arm / "cases" / key).mkdir(parents=True)
            receipts[arm]["outputs"][key] = {}
        identity = case.target.sha256
        if identity not in receipts[ARMS[0]]["identities"]:
            self_test, _ = renderer.render(case.target, original, case.target, original)
            for arm in ARMS:
                receipts[arm]["identities"][identity] = save(out / arm / f"identity-{identity}.png", self_test[arm])
        readouts[key] = {}
        for role, picture in case.references.items():
            if monotonic()-began > MACHINE_SECONDS:
                raise TimeoutError("Exceeded the candidate comparison budget")
            style = checked_rgb(picture.path, picture.sha256)
            outputs, info = renderer.render(case.target, original, picture, style)
            for arm, frame in outputs.items():
                path = out / arm / "cases" / key / f"{role}.png"
                receipts[arm]["outputs"][key][role] = dict(reference=picture.sha256, output=save(path, frame),
                                                            shape=list(frame.shape))
            readouts[key][role] = info
        print(key, flush=True)
    json_to(out / "exports.json", receipts)
    cases, changes = score_cases(base, out, cases, archives, manifest, receipts)
    passing = {arm: [name for name, row in cases.items() if row["passes"][arm]] for arm in receipts}
    candidate = set(passing["partial"])
    targets = {}
    for arm in ("13", "nearest"):
        novel = candidate.difference(passing[arm])
        targets[arm] = dict(local=any(name.startswith(("wall/", "skin/")) for name in novel),
                            negative=any(name.startswith("neg/") for name in novel),
                            retains=set(passing[arm]) <= candidate)
    keep_checks = not any(row["lost"] for row in changes["partial"].values())
    film_passes = sum(name.startswith("film/") for name in candidate)
    advances = keep_checks and film_passes == CASE_COUNTS["film"] and all(
        all(rules.values()) for rules in targets.values())
    script = Path(__file__)
    json_to(out / "results.json", dict(model=renderer.model.provenance, exports=digest(out / "exports.json"),
            script=digest(script), protocol=digest(script.with_name("partial-semantic-color-protocol.md")),
            baseline=BASELINE_EXPORTS, cases=cases, changes=changes, matches=readouts, passes=passing,
            tests=targets, keep_checks=keep_checks, film_passes=film_passes, advances=advances))
    print("complete passes:", {name:len(values) for name,values in passing.items()}, "advance:", advances, flush=True)


if __name__ == "__main__":
    parser = ArgumentParser(description=__doc__)
    parser.add_argument("base", type=Path)
    parser.add_argument("out", type=Path)
    run(**vars(parser.parse_args()))
