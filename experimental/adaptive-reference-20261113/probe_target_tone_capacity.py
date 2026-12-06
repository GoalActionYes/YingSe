"""Measure the limits of one global tone curve using offline author targets."""

from argparse import ArgumentParser
from itertools import combinations_with_replacement, product
from pathlib import Path
from time import monotonic

import numpy as np
from scipy.optimize import isotonic_regression

from probe_authored_output_envelope import score
from probe_authored_portrait_axis_limits import cohort
from probe_authored_split_components import reconstruct
from probe_lutbench_shared_look_coverage import LUMA
from probe_target_mirror_chroma import json_to, panel, save
from probe_warmth_development_workbench import STRENGTH
from spatial_render import finish_spatial


LUMA_CODES = np.array((2126, 7152, 722), dtype=np.int32)
CODE_SCALE = int(LUMA_CODES.sum())
ROUNDING_ALLOWANCE = 1.5


def luma_codes(rgb):
    return (rgb.astype(np.int32) * LUMA_CODES).sum(axis=-1, dtype=np.int32)


def integer_errors(source, goal):
    """Exact integer L1 costs, with and without a nondecreasing constraint."""
    order = np.argsort(source, kind="stable")
    sorted_source, goal = source[order], goal[order]
    group_start = np.r_[0, np.flatnonzero(np.diff(sorted_source)) + 1]
    group_size = np.diff(np.r_[group_start, goal.size])
    thresholds = np.unique(goal)
    ordered, unconstrained = 0, 0
    for low, high in zip(thresholds[:-1], thresholds[1:], strict=True):
        positive = goal >= high
        positive_per_group = np.add.reduceat(positive, group_start, dtype=np.int64)
        total_negative = goal.size - positive.sum()
        # Moving the cut past a group adds its positive count and removes its negative count.
        cut_change = np.cumsum(2 * positive_per_group - group_size)
        best_cut = total_negative + min(0, int(cut_change.min()))
        free_cut = np.minimum(positive_per_group, group_size - positive_per_group).sum()
        ordered += (int(high) - int(low)) * int(best_cut)
        unconstrained += (int(high) - int(low)) * int(free_cut)
    return ordered, unconstrained


def curve(source, target):
    support, inverse, counts = np.unique(source, return_inverse=True, return_counts=True)
    observations = np.bincount(inverse, weights=target) / counts
    return support, isotonic_regression(observations, weights=counts).x


def crossfit(source, target):
    levels = luma_codes(source)
    endpoint = luma_codes(target) / CODE_SCALE
    row, col = np.ogrid[:levels.shape[0], :levels.shape[1]]
    blocks = (row // 16 + col // 16) % 2
    fitted = np.empty(levels.shape)
    for fold in (0, 1):
        train = blocks == fold
        support, tone = curve(levels[train], endpoint[train])
        fitted[~train] = np.interp(levels[~train], support, tone)
    return fitted


def floors(source, target, area):
    ordered, unconstrained = integer_errors(source[area], np.rint(target[area]).astype(np.int16))
    divisor = 3 * float(max(LUMA))
    ordered_luma, free_luma = ordered / area.sum(), unconstrained / area.sum()
    return {
        "ordered_integer_luma": ordered_luma,
        "free_integer_luma": free_luma,
        "ordered_rgb_floor": max(0., ordered_luma - ROUNDING_ALLOWANCE) / divisor,
        "free_rgb_floor": max(0., free_luma - ROUNDING_ALLOWANCE) / divisor,
    }


def controls():
    np.testing.assert_array_equal(LUMA, LUMA_CODES / CODE_SCALE)
    source = np.array([0, 1, 1, 2, 2])
    inverse = source.copy()
    curves = np.array(list(product(range(4), repeat=3)))
    monotone = np.array(list(combinations_with_replacement(range(4), 3)))
    for outcome in product(range(4), repeat=source.size):
        target = np.array(outcome)
        best = int(np.abs(monotone[:, inverse] - target).sum(axis=1).min())
        free = int(np.abs(curves[:, inverse] - target).sum(axis=1).min())
        assert integer_errors(source, target) == (best, free)
    gray = np.tile(np.repeat(np.arange(16, 112, 3, dtype=np.uint8), 2), (64, 1))
    neutral = np.repeat(gray[..., None], 3, axis=-1)
    for desired in (neutral, neutral + 20):
        fitted = crossfit(neutral, desired)
        restored, _ = reconstruct(fitted, np.zeros_like(neutral, dtype=float))
        np.testing.assert_array_equal(restored, desired)


def run(base, out, reverse):
    start = monotonic()
    controls()
    out.mkdir()
    cases, board = {}, {}
    rows = sorted(cohort(base), key=lambda row: row[0], reverse=reverse)
    for key, source, edited, existing, masks, paired in rows:
        print(key, flush=True)
        wanted = finish_spatial(source, edited, STRENGTH)
        target_luma = luma_codes(wanted) / CODE_SCALE
        output, limited = reconstruct(crossfit(source, wanted), wanted - target_luma[..., None])
        given_rgb = save(out / f"{key}-curve.png", output)
        levels = luma_codes(source)
        cases[key] = {
            "size": list(source.shape[:2]),
            "region_floors": {name: floors(levels, target_luma, region)
                              for name, region in masks.items() if region.sum() >= 64},
            "score_curve": score((source, output), source, wanted, masks),
            "score_13": score((existing["unchanged"], existing["authored"]), source, wanted, masks),
            "score_paired": score((source, paired), source, wanted, masks),
            "gamut_limited_fraction": limited,
            "curve_sha256": given_rgb,
        }
        board[key] = {"source": source, "version 13": existing["authored"], "single curve": output,
                      "paired RGB": paired, "author target": wanted}
    artwork = panel(out / "compare.png", dict(sorted(board.items())))
    json_to(out / "evidence.json", {"cases": cases, "board": artwork, "luma_rgb8_weights": LUMA.tolist(),
                                  "rounding_allowance_rgb8": ROUNDING_ALLOWANCE})
    print(f"Completed in {monotonic() - start:.2f} seconds", flush=True)


if __name__ == "__main__":
    parser = ArgumentParser(description=__doc__)
    parser.add_argument("base", type=Path)
    parser.add_argument("output", type=Path)
    parser.add_argument("--reverse", action="store_true")
    args = parser.parse_args()
    run(args.base, args.output, args.reverse)
