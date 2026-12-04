"""Measure available authored colour increments from two ordinary-image exports."""
from argparse import ArgumentParser
from itertools import combinations
from pathlib import Path
from time import monotonic

import numpy as np
from scipy.optimize import linprog

from probe_authored_portrait_axis_limits import MANIFESTS, cohort
from probe_lutbench_shared_look_coverage import measure
from probe_signature_portrait_opposed_grades import passed_image
from probe_target_mirror_chroma import checked_json, checked_rgb, digest, json_to, panel, save
from probe_warmth_development_workbench import CHECKPOINT, STRENGTH
from spatial_render import finish_spatial


ARCHIVE_SHA = "4fe9e89aea3f87c4813fc96923976a449a7545f93f1fdfbe4af4d37972a4f201"
PROTOCOL = Path(__file__).with_name("grade-images-increment-capacity-protocol.md")
ROLES = ("unchanged", "authored")
BATCH = 8192
LIMIT = 120
TOLERANCE = 1e-8
TRIANGLE_EDGES = np.array(((1., 0.), (0., 1.), (1., 1.)))
TRIANGLE_LIMITS = np.array((0., 0., 1.))
CROSSINGS = np.array(list(combinations(range(12), 2)))


def constrained_fit(start, desired, slopes):
    """The L1 objective is linear between residual sign changes and active gamut limits."""
    shape = (len(start), 3)
    normals = np.concatenate((np.broadcast_to(TRIANGLE_EDGES, shape + (2,)), slopes, slopes, slopes), axis=1)
    offsets = np.concatenate((np.broadcast_to(TRIANGLE_LIMITS, shape), desired, -start, 255 - start), axis=1)
    left, right = CROSSINGS.T
    a, b = normals[:, left], normals[:, right]
    y, z = offsets[:, left], offsets[:, right]
    det = a[..., 0] * b[..., 1] - a[..., 1] * b[..., 0]
    divisor = np.where(det == 0, 1, det)
    weight = np.stack(((y * b[..., 1] - z * a[..., 1]) / divisor,
                       (z * a[..., 0] - y * b[..., 0]) / divisor), axis=-1)
    value = start[:, None] + weight @ slopes.transpose(0, 2, 1)
    valid = ((det != 0) & (weight >= -TOLERANCE).all(axis=-1) & (weight.sum(axis=-1) <= 1 + TOLERANCE)
             & ((value >= -TOLERANCE) & (value <= 255 + TOLERANCE)).all(axis=-1))
    error = np.abs(value - (start + desired)[:, None]).mean(axis=-1)
    error[~valid] = np.inf
    rows = np.arange(len(start))
    best = error.argmin(axis=-1)
    if not np.isfinite(error[rows, best]).all():
        raise ValueError("Missing a feasible blend although the original is available")
    return value[rows, best], error[rows, best]


def signed_lower(desired, slopes):
    """Exact unconstrained L1 distance to the span of the two RGB directions."""
    first, second = slopes.transpose(2, 0, 1)
    normal = np.cross(first, second)
    size = np.abs(normal).max(axis=1)
    full_plane = size != 0
    lower = np.empty(len(desired))
    lower[full_plane] = np.abs((normal * desired).sum(axis=1)[full_plane]) / (3 * size[full_plane])
    axis = np.where((first != 0).any(axis=1, keepdims=True), first, second)[~full_plane]
    want = desired[~full_plane]
    breaks = np.divide(want, axis, out=np.zeros_like(want), where=axis != 0)
    lower[~full_plane] = np.abs(breaks[..., None] * axis[:, None] - want[:, None]).mean(axis=-1).min(axis=-1)
    return lower


def confirm_lp(original, desired, directions, bounded):
    width = len(original)
    identity = np.eye(width)
    coefficients = [np.c_[directions, -identity], np.c_[-directions, -identity]]
    limits = [desired, -desired]
    if bounded:
        coefficients.extend((np.c_[directions, np.zeros_like(identity)],
                             np.c_[-directions, np.zeros_like(identity)],
                             np.array(((1., 1., 0., 0., 0.),))))
        limits.extend((255 - original, original, np.array((1.,))))
    result = linprog(np.r_[0., 0., np.ones(width) / width], A_ub=np.concatenate(coefficients),
                     b_ub=np.concatenate(limits), bounds=[(0, None) if bounded else (None, None)] * 2
                     + [(0, None)] * width, method="highs")
    if not result.success:
        raise ValueError(f"Independent optimisation failed: {result.message}")
    return result.fun


def limits_for_region(goal, choices):
    if np.abs(goal).mean() < 1:
        return None
    projection = (choices * goal[..., None]).sum(axis=1)
    max_by_pixel = np.maximum(projection.max(axis=1), 0)
    return float((max_by_pixel.sum() + .5 * np.abs(goal).sum()) / (goal ** 2).sum())


def calculate(original, target, directions):
    start = original.reshape(-1, 3).astype(float)
    desired = target.reshape(-1, 3).astype(float) - start
    slopes = directions.reshape(-1, 3, 2).astype(float)
    fits = {key: np.empty_like(start, dtype=np.uint8) for key in ("only_13", "both")}
    lower = {key: np.empty(len(start)) for key in ("only_13", "both", "signed")}
    for offset in range(0, len(start), BATCH):
        chunk = slice(offset, offset + BATCH)
        both = slopes[chunk]
        single = both.copy()
        single[..., 1] = 0
        for key, values in (("only_13", single), ("both", both)):
            best, error = constrained_fit(start[chunk], desired[chunk], values)
            fits[key][chunk] = np.rint(np.clip(best, 0, 255)).astype(np.uint8)
            lower[key][chunk] = error
        lower["signed"][chunk] = signed_lower(desired[chunk], both)
    if np.any(lower["both"] > lower["only_13"] + TOLERANCE) or np.any(lower["signed"] > lower["both"] + TOLERANCE):
        raise ValueError("The relaxed options must contain the constrained options")
    samples = np.linspace(0, len(start) - 1, 12, dtype=int)
    checks = []
    for index in samples:
        for key, bounded in (("both", True), ("signed", False)):
            check = confirm_lp(start[index], desired[index], slopes[index], bounded)
            checks.append(float(abs(check - lower[key][index])))
    if max(checks) > TOLERANCE:
        raise ValueError("Independent linear program disagrees with the analytic result")
    return {key: val.reshape(original.shape) for key, val in fits.items()}, lower, desired, slopes, checks


def run(base, output, reverse):
    started = monotonic()
    source = base / "grade-images-safety-search-20261205-a"
    previous = checked_json(source / "results.json", ARCHIVE_SHA)
    if previous["baseline"] != CHECKPOINT or previous["strength"] != STRENGTH:
        raise ValueError("The two-image output archive has a different baseline")
    sequence = list(cohort(base))
    output.mkdir()
    rows, boards, diagnostics = {}, {}, []
    for name, original, edited, baseline, masks, paired in (sequence[::-1] if reverse else sequence):
        expected = finish_spatial(original, edited, STRENGTH)
        record = previous["results"][name]
        external = {phase: checked_rgb(source / name / phase / "output.png", record[phase]["output_sha256"]) for phase in ROLES}
        directions = np.stack([np.subtract(frames["authored"], frames["unchanged"], dtype=np.int16)
                               for frames in (baseline, external)], axis=-1)
        images, lower, goal, slopes, checks = calculate(original, expected, directions)
        diagnostics.extend(checks)
        cases = {}
        for region, mask in masks.items():
            keep = mask.ravel()
            parts = {key: measure(frame, original, expected, mask) for key, frame in {
                "only_13": images["only_13"], "both": images["both"],
                "ordinary_13": baseline["authored"], "grade_images": external["authored"], "known_pair": paired,
            }.items()}
            cases[region] = {"scores": parts,
                             "minimum_mae": {key: float(value[keep].mean()) for key, value in lower.items()},
                             "projection_upper": {"only_13": limits_for_region(goal[keep], slopes[keep, :, :1]),
                                                  "both": limits_for_region(goal[keep], slopes[keep])}}
        rows[name] = {"scores": cases, "sha256": {mode: save(output / f"{name}-{mode}.png", picture)
                                                  for mode, picture in images.items()},
                      "unchanged_equals_target_assumed": True,
                      "passes": {mode: passed_image({region: score["scores"][mode] for region, score in cases.items()})
                                 for mode in images}}
        boards[name] = {"target": original, "ordinary 13": baseline["authored"], "Grade Images": external["authored"],
                        "offline mixture": images["both"], "authored expected": expected}
        print(name, rows[name]["passes"], flush=True)
        if monotonic() - started > LIMIT:
            raise TimeoutError("The fixed comparison reached its per-run compute budget")
    json_to(output / "results.json", {"archive_sha256": ARCHIVE_SHA, "baseline": CHECKPOINT, "strength": STRENGTH,
                                      "inputs": MANIFESTS, "script_sha256": digest(Path(__file__)),
                                      "protocol_sha256": digest(PROTOCOL), "independent_lp_tests": len(diagnostics),
                                      "max_lp_difference": max(diagnostics), "cases": dict(sorted(rows.items())),
                                      "board_sha256": panel(output / "compare.png", dict(sorted(boards.items())))})


if __name__ == "__main__":
    parser = ArgumentParser(description=__doc__)
    parser.add_argument("base", type=Path)
    parser.add_argument("output", type=Path)
    parser.add_argument("--reverse", action="store_true")
    run(**vars(parser.parse_args()))
