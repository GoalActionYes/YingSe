"""Test whether original colour adds useful information to a tone curve."""

from argparse import ArgumentParser
from pathlib import Path
from time import monotonic

import numpy as np
from scipy.optimize import lsq_linear

from probe_authored_output_envelope import score
from probe_authored_portrait_axis_limits import cohort
from probe_authored_split_components import reconstruct
from probe_canon_authored_cross_scene import reference_pairs
from probe_lutbench_shared_look_coverage import LUMA
from probe_target_mirror_chroma import digest, json_to, panel, save
from probe_warmth_development_workbench import STRENGTH
from spatial_render import finish_spatial


PROTOCOL = Path(__file__).with_name("colour-conditioned-tone-curve-protocol.md")
MODES = ("brightness", "colour")
KNOTS = {"brightness": np.array([0, 32, 64, 128, 192, 224, 255]) / 255,
         "colour": np.array([0, 64, 128, 192, 255]) / 255}
BUDGET = 120


def fold_indices(shape):
    row, col = np.ogrid[:shape[0], :shape[1]]
    fold = (row // 16 + col // 16) % 2
    sampled = (row % 4 == 1) & (col % 4 == 1)
    return fold, sampled


def design(rgb, name):
    channels = rgb.astype(np.float64) / 255
    luma = channels @ LUMA
    knots = KNOTS[name]
    ramps = np.clip((luma[..., None] - knots[:-1]) / np.diff(knots), 0, 1)
    fields = [np.ones_like(luma[..., None]), ramps]
    if name == "colour":
        fields.append(channels[..., [0, 2]] - channels[..., 1:2])
    return np.concatenate(fields, axis=-1)


def solve(source, wanted, where, name):
    features = design(source[where], name)
    desired = (wanted[where] @ LUMA) / 255
    lower, upper = np.zeros(7), np.ones(7)
    if name == "colour":
        lower[-2:], upper[-2:] = -.5, .5
    fitted = lsq_linear(features, desired, bounds=(lower, upper), method="bvls", tol=1e-10)
    if not fitted.success:
        raise ValueError(f"Tone fit failed: {fitted.message}")
    return fitted.x


def apply(rgb, weights, name):
    return (design(rgb, name) @ weights).clip(0., 1.) * 255


def project_tone(luma, wanted):
    exact_chroma = wanted - (wanted @ LUMA)[..., None]
    return reconstruct(luma, exact_chroma)


def held_blocks(original, wanted, name):
    fold, sampled = fold_indices(original.shape)
    predicted = np.empty(original.shape[:2])
    fits = []
    for arm in (0, 1):
        train = (fold == arm) & sampled
        weights = solve(original, wanted, train, name)
        hold = fold != arm
        predicted[hold] = apply(original[hold], weights, name)
        fits.append({"fit_fold": arm, "pixels": int(train.sum()), "coefficients": weights.tolist()})
    return predicted, fold, fits


def controls():
    neutral = np.repeat(np.tile(np.arange(256, dtype=np.uint8), (64, 1))[..., None], 3, axis=-1)
    for name in MODES:
        identity, _, _ = held_blocks(neutral, neutral, name)
        np.testing.assert_array_equal(project_tone(identity, neutral)[0], neutral)
    pair = np.array([[120, 120, 120], [103, 130, 71]], dtype=np.uint8)
    np.testing.assert_allclose(pair @ LUMA, [120, 120], atol=1e-10)
    synthetic = np.tile(np.repeat(pair, 16, axis=0)[None, ...], (64, 2, 1))
    offset = np.rint(.4 * (synthetic[..., 0].astype(np.int16) - synthetic[..., 1]))
    wanted = (synthetic + offset[..., None]).astype(np.uint8)
    for mode in MODES:
        tone, _, _ = held_blocks(synthetic, wanted, mode)
        candidate, _ = project_tone(tone, wanted)
        error = float(np.abs(candidate.astype(np.int16) - wanted).mean())
        if mode == "colour":
            assert error == 0, error
        else:
            assert error >= 5, error


def evaluate_case(out, key, original, wanted, reference, masks):
    before = reference["unchanged"]
    after = finish_spatial(before, reference["authored"], STRENGTH)
    ref_fold, ref_sampled = fold_indices(before.shape)
    training = (ref_fold == 0) & ref_sampled
    frames = {}
    results = {}
    for name in MODES:
        held, fold, fits = held_blocks(original, wanted, name)
        weights = solve(before, after, training, name)
        transfer = apply(original, weights, name)
        modes = {"target-held": held, "reference-pair": transfer}
        outputs = {key: project_tone(luma, wanted) for key, luma in modes.items()}
        frames[name] = {purpose: frame for purpose, (frame, _) in outputs.items()}
        results[name] = {purpose: {"file_sha256": save(out / f"{key}-{name}-{purpose}.png", frame),
                                   "gamut_limited": limited,
                                   "scores": score((original, frame), original, wanted, masks)}
                         for purpose, (frame, limited) in outputs.items()}
        results[name]["target-held"]["fits"] = fits
        results[name]["target-held"]["per_fold"] = [
            score((original, frames[name]["target-held"]), original, wanted,
                  {zone: area & (fold == side) for zone, area in masks.items()
                   if (area & (fold == side)).sum() >= 64})
            for side in (0, 1)
        ]
        results[name]["reference-pair"]["fit"] = {"pixels": int(training.sum()), "coefficients": weights.tolist()}
    return results, frames


def run(base, out, reverse):
    start = monotonic()
    controls()
    references = dict(reference_pairs(base))
    out.mkdir()
    rows, comparison = {}, {}
    for name, original, edited, baseline, masks, paired in sorted(cohort(base), key=lambda row: row[0], reverse=reverse):
        wanted = finish_spatial(original, edited, STRENGTH)
        rows[name], frames = evaluate_case(out, name, original, wanted, references[name], masks)
        rows[name]["original_13"] = score((baseline["unchanged"], baseline["authored"]), original, wanted, masks)
        rows[name]["paired_rgb"] = score((original, paired), original, wanted, masks)
        for mode in ("target-held", "reference-pair"):
            comparison[f"{name} / {mode}"] = {"target": original, "brightness": frames["brightness"][mode],
                                               "colour": frames["colour"][mode], "known paired RGB": paired,
                                               "author target": wanted}
        print(name, {method: {purpose: info["scores"]["passed"]["joint"] for purpose, info in data.items()}
                     for method, data in rows[name].items() if method in MODES}, flush=True)
    artwork = panel(out / "compare.png", dict(sorted(comparison.items())))
    json_to(out / "results.json", {"protocol": digest(PROTOCOL), "cases": dict(sorted(rows.items())), "board": artwork})
    elapsed = monotonic() - start
    if elapsed > BUDGET:
        raise TimeoutError(f"Exceeded the frozen run budget ({elapsed:.2f}s)")
    print(f"Completed in {elapsed:.2f}s", flush=True)


if __name__ == "__main__":
    parser = ArgumentParser(description=__doc__)
    parser.add_argument("base", type=Path)
    parser.add_argument("out", type=Path)
    parser.add_argument("--reverse", action="store_true")
    args = parser.parse_args()
    run(args.base, args.out, args.reverse)
