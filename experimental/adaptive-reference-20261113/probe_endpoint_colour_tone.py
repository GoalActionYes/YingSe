"""Calibrate luma by hue and chroma at the existing full-strength 13 endpoint."""

from argparse import ArgumentParser
from pathlib import Path
from time import monotonic

import numpy as np

from probe_authored_portrait_axis_limits import cohort
from probe_authored_split_components import reconstruct
from probe_chromaticity_tone_consensus import BASELINE, BASELINE_SHA, build_inputs, truth
from probe_darktable_info_balance import output_metrics
from probe_lutbench_shared_look_coverage import LUMA
from probe_signature_portrait_opposed_grades import passed_image
from probe_target_mirror_chroma import checked_json, checked_rgb, digest, json_to, panel, save
from probe_warmth_development_workbench import STRENGTH
from spatial_render import finish_spatial


GRID = 33
STEP = 16
METHODS = ("raw-colour", "endpoint-colour", "same-mean")
CASES = ("copyroom-4-from-living-0-capture", "living-4-from-copyroom-0-capture",
         "gold-home", "gold-statue", "repid-0804", "repid-1831")
PROTOCOL = Path(__file__).with_name("endpoint-colour-tone-protocol.md")


def split_colour(rgb):
    light = np.einsum("...c,c->...", rgb, LUMA)
    contrast = rgb[..., (0, 2)] - light[..., None]
    return light, contrast / STEP + (GRID - 1) / 2


def grid_weights(coords):
    cell = np.floor(coords).astype(np.int32)
    fractions = coords - cell
    for r in (0, 1):
        for b in (0, 1):
            weights = (fractions[..., 0] if r else 1 - fractions[..., 0]) * (
                fractions[..., 1] if b else 1 - fractions[..., 1])
            yield (cell[..., 0] + r) * GRID + cell[..., 1] + b, weights


def accumulate(light, coords):
    step = max(1, (max(light.shape) + 383) // 384)
    light = light[::step, ::step]
    coords = coords[::step, ::step]
    totals = np.zeros(GRID * GRID)
    masses = np.zeros_like(totals)
    for index, weight in grid_weights(coords):
        masses += np.bincount(index.ravel(), weight.ravel(), minlength=masses.size)
        totals += np.bincount(index.ravel(), (light * weight).ravel(), minlength=totals.size)
    return masses, np.divide(totals, masses, out=totals, where=masses > 0)


def correction(light, old_colour, reference_stats):
    count, group_mean = accumulate(light, old_colour)
    ref_count, ref_mean = reference_stats
    both = (count >= 128) & (ref_count >= 128)
    lookup = np.where(both, (ref_mean - group_mean).clip(-32, 32), 0.)
    shift = np.zeros_like(light)
    support = np.zeros_like(light)
    for index, weight in grid_weights(old_colour):
        shift += STRENGTH * lookup[index] * weight
        support += both[index] * weight
    return shift, {"shared_bins": int(both.sum()), "average_support": float(support.mean()),
                   "mean_shift": float(shift.mean()), "absolute_shift": float(np.abs(shift).mean())}


def render(target, baseline, reference):
    if np.array_equal(target, reference):
        return dict.fromkeys(METHODS, target), {"same_image": True}
    endpoint = ((baseline.astype(float) - (1 - STRENGTH) * target) / STRENGTH).clip(0, 255)
    out_light, endpoint_coords = split_colour(endpoint)
    _, raw_coords = split_colour(target)
    ref_stats = accumulate(*split_colour(reference))
    raw, raw_info = correction(out_light, raw_coords, ref_stats)
    changed, endpoint_info = correction(out_light, endpoint_coords, ref_stats)
    light, _ = split_colour(baseline)
    chroma = baseline - light[..., None]
    variants, metadata = {}, {"raw-colour": raw_info, "endpoint-colour": endpoint_info}
    for arm, shift in zip(METHODS, (raw, changed, changed.mean()), strict=True):
        desired_y = (light + shift).clip(0, 255)
        output, limited = reconstruct(desired_y, chroma)
        variants[arm] = output
        metadata.setdefault(arm, {}).update(gamut_limited=limited,
                                           y_rounding_error=float(np.abs(split_colour(output)[0] - desired_y).max()))
    return variants, metadata


def controls():
    source = np.full((144, 144, 3), 125, dtype=np.uint8)
    styled = source.copy()
    styled[:, :72] = [165, 114, 115]
    styled[:, 72:] = [90, 135, 128]
    reference = styled.copy()
    reference[:, :72] += 12
    reference[:, 72:] -= 12
    before = finish_spatial(source, styled, STRENGTH)
    expected = finish_spatial(source, reference, STRENGTH)
    results, _ = render(source, before, reference)
    error = lambda frame: np.abs(frame.astype(float) - expected).mean()
    assert error(results["endpoint-colour"]) <= 1
    assert error(results["raw-colour"]) >= 6 and error(results["same-mean"]) >= 6
    for unchanged in render(source, before, source)[0].values():
        np.testing.assert_array_equal(unchanged, source)


def run(base, out, reverse):
    start = monotonic()
    controls()
    out.mkdir()
    fixed, states = build_inputs(base, checked_json(base / BASELINE / "results.json", BASELINE_SHA))
    estimates = {}
    for key in sorted(CASES, reverse=reverse):
        scene = fixed[key]
        estimates[key] = {}
        for phase, reference in scene["states"].items():
            frames, analysis = render(scene["target"], scene["baseline"][phase], reference)
            estimates[key][phase] = {"analysis": analysis, "pngs": {
                arm: save(out / f"{key}-{phase}-{arm}.png", img) for arm, img in frames.items()}}
        print(key, flush=True)
    json_to(out / "predictions.json", dict(sorted(estimates.items())))

    answers = {name: (source, authored, masks) for name, source, authored, _, masks, _ in cohort(base)}
    scored, comparison = {}, {}
    for key, regimes in sorted(estimates.items()):
        scene = fixed[key]
        target = scene["target"]
        wanted, masks = truth(base, states, scene, answers)
        variants = {"13": scene["baseline"]}
        for arm in METHODS:
            variants[arm] = {phase: checked_rgb(out / f"{key}-{phase}-{arm}.png", row["pngs"][arm])
                             for phase, row in regimes.items()}
        scores = {arm: output_metrics(target, wanted, frames, masks) for arm, frames in variants.items()}
        losses = {arm: [(phase, name) for phase, regions in scores["13"]["results"].items()
                        for name, row in regions.items() if passed_image({name: row}) and
                        not passed_image({name: scores[arm]["results"][phase][name]})] for arm in METHODS}
        scored[key] = {"scores": scores, "previous_passing_regions_lost": losses}
        comparison[key] = {arm: variants[arm]["on"] for arm in ("13", *METHODS)}
        comparison[key]["expected"] = wanted
    json_to(out / "evidence.json", {"cases": scored, "board_sha256": panel(out / "compare.png", comparison),
                                  "predictions_sha256": digest(out / "predictions.json"),
                                  "protocol_sha256": digest(PROTOCOL), "baseline_sha256": BASELINE_SHA})
    print(f"Completed in {monotonic() - start:.2f} seconds", flush=True)


if __name__ == "__main__":
    parser = ArgumentParser(description=__doc__)
    parser.add_argument("base", type=Path)
    parser.add_argument("output", type=Path)
    parser.add_argument("--reverse", action="store_true")
    args = parser.parse_args()
    run(args.base, args.output, args.reverse)
