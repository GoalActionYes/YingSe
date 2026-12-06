"""Test ordinary reference luminance curves agreed by independent color groups."""

from argparse import ArgumentParser
from pathlib import Path
from time import monotonic

import numpy as np
from PIL import Image, ImageOps

from probe_authored_portrait_axis_limits import cohort
from probe_authored_reference_original_axes import originals
from probe_canon_authored_cross_scene import reference_pairs
from probe_darktable_info_balance import output_metrics
from probe_equalizer_hue_replay import regions_for
from probe_equalizer_reference_identifiability import load_archive
from probe_luma_chroma_decouple import LUMA, combine_linear, encoded, linear
from probe_region_neutral_offset import author_baselines
from probe_relative_edge_contrast import GAINS, STOPS, command_contrast, compare_y, exposure, planned_cases
from probe_signature_portrait_opposed_grades import passed_image
from probe_target_mirror_chroma import checked_json, checked_rgb, json_to, panel, save
from probe_warmth_development_workbench import STRENGTH
from spatial_render import finish_spatial


BASELINE = "relative-edge-contrast-20261205-a"
BASELINE_SHA = "6ca7248d930ab683757024a91feecf9ea55fb3390f37d4853b11d90dd83a0793"
METHODS = ("target-luma", "global-curve", "group-consensus")
MIN_BIN = 128
CELLS = 8


def percentiles(values):
    if values.size < MIN_BIN:
        return None
    ranks = np.quantile(values, (.2, .5, .8))
    return ranks if ranks[2] - ranks[0] >= .35 else None


def profile(image):
    thumbnail = np.array(ImageOps.contain(Image.fromarray(image), (384, 384), Image.Resampling.LANCZOS))
    rgb = linear(thumbnail)
    light = rgb @ LUMA
    valid = (light >= .015) & (light <= .9)
    selected = rgb[valid]
    depths = np.log2(light[valid])
    fractions = selected[:, (0, 2)] / selected.sum(axis=1)[:, None]
    coords = np.minimum((fractions * CELLS).astype(np.intp), CELLS - 1)
    labels = coords[:, 0] * CELLS + coords[:, 1]
    all_groups = {}
    for group in np.unique(labels):
        chosen = depths[labels == group]
        spread = percentiles(chosen)
        if spread is not None:
            all_groups[int(group)] = (len(chosen), spread)
    return {"groups": all_groups, "whole": percentiles(depths), "pixels": len(depths)}


def fit(target, reference, pivot):
    slope = (reference[2] - reference[0]) / (target[2] - target[0])
    adjustment = reference[1] - pivot - slope * (target[1] - pivot)
    return np.array([slope, adjustment])


def estimate(target, reference):
    if target["whole"] is None or reference["whole"] is None:
        return None, None, {"route": "insufficient-range"}
    pivot = target["whole"][1]
    single = fit(target["whole"], reference["whole"], pivot)
    full = target["groups"]
    guide = reference["groups"]
    shared = sorted(set(full) & guide.keys())
    coverage = sum(full[key][0] for key in shared) / target["pixels"]
    facts = {"shared_groups": len(shared), "target_coverage": coverage, "global_raw": single.tolist(),
             "pivot": float(pivot)}
    if len(shared) < 3 or coverage < .35:
        return single, None, {**facts, "route": "insufficient-groups"}
    modes = np.stack([fit(full[key][1], guide[key][1], pivot) for key in shared])
    center = np.median(modes, axis=0)
    good = np.all(np.abs(modes - center) <= [.20, .25], axis=1)
    facts.update({"votes": {str(key): row.tolist() for key, row in zip(shared, modes, strict=True)},
                  "agreements": int(good.sum())})
    if good.sum() * 3 < 2 * len(shared):
        return single, None, {**facts, "route": "disagreement"}
    return single, np.median(modes[good], axis=0), {**facts, "route": "consensus"}


def render(target, baseline, reference, cache):
    if np.array_equal(target, reference):
        return dict.fromkeys(METHODS, target.copy()), {"route": "identity"}
    key = (target.shape, target.tobytes())
    if key not in cache:
        cache[key] = profile(target)
    global_fit, local_fit, receipt = estimate(cache[key], profile(reference))
    y = linear(target) @ LUMA
    origin = np.repeat(encoded(y)[..., None], 3, axis=-1).round().astype(np.uint8)
    color = linear(baseline)
    images = {}
    for name, curve in zip(METHODS, (None, global_fit, local_fit), strict=True):
        guide = origin
        if curve is not None:
            slope, exposure_step = np.clip(curve, [.65, -.75], [1.55, .75])
            log_y = np.log2(np.maximum(y, 1e-8))
            pivot = receipt["pivot"]
            changed = np.exp2(pivot + (log_y - pivot) * slope + exposure_step)
            applied = np.repeat(encoded(np.where(y > 0, changed, 0))[..., None], 3, axis=-1).round().astype(np.uint8)
            guide = finish_spatial(origin, applied, STRENGTH)
        images[name], _ = combine_linear(guide, color)
    receipt["consensus_raw"] = local_fit.tolist() if local_fit is not None else None
    return images, receipt


def build_inputs(base, frozen):
    states, _ = load_archive(base)
    cases = {}
    for key, name, label, off, on in planned_cases(states):
        old = frozen["cases"][key]
        baseline = {p: checked_rgb(base / BASELINE / f"{key}-{p}-13.png", old["artifacts"][p]["13"])
                    for p in ("off", "on")}
        cases[key] = {"target": states[name]["off"], "states": {"off": off, "on": on},
                      "baseline": baseline, "kind": label, "scene": name}
    author = author_baselines(base)
    targets = originals(base)
    for name, states_by_role in reference_pairs(base):
        phases = ("off", "on")
        source_order = ("unchanged", "authored")
        cases[name] = {"target": targets[name], "kind": "author", "scene": name,
                       "states": {p: states_by_role[phase] for p, phase in zip(phases, source_order, strict=True)},
                       "baseline": {p: author[name][r] for p, r in zip(phases, source_order, strict=True)}}
    return cases, states


def truth(base, states, record, authors):
    target, label, scene = (record[k] for k in ("target", "kind", "scene"))
    if label == "author":
        original, edited, masks = authors[scene]
        np.testing.assert_array_equal(original, target)
        return finish_spatial(original, edited, STRENGTH), masks
    if label in GAINS:
        edited = command_contrast(target, GAINS[label])
    elif label in STOPS:
        edited = exposure(target, STOPS[label])
    else:
        edited = target if label == "capture" else states[scene][label]
    expected = finish_spatial(target, edited, STRENGTH)
    return expected, regions_for(scene, target, expected)


def evaluate(base, out, data, states, prediction):
    authors = {name: (original, edited, masks) for name, original, edited, _, masks, _ in cohort(base)}
    rows, boards = {}, {}
    for name, record in sorted(data.items()):
        original = record["target"]
        target, masks = truth(base, states, record, authors)
        versions = {"13": record["baseline"]}
        for method in METHODS:
            versions[method] = {
                p: checked_rgb(out / f"{name}-{p}-{method}.png", prediction[name][p]["outputs"][method])
                for p in ("off", "on")
            }
        reports = {method: {"luma": compare_y(frames["off"], frames["on"], original, target),
                            "full": output_metrics(original, target, frames, masks)}
                   for method, frames in versions.items()}
        old, candidate = (reports[method]["full"]["results"] for method in ("13", "group-consensus"))
        losses = [(state, region) for state, scores in old.items() for region, row in scores.items()
                  if passed_image({region: row}) and not passed_image({region: candidate[state][region]})]
        rows[name] = {"kind": record["kind"], "methods": reports, "previous_passing_regions_lost": losses}
        boards[name] = {"target": original, "13": versions["13"]["on"], "global": versions["global-curve"]["on"],
                        "group consensus": versions["group-consensus"]["on"], "desired": target}
    return rows, panel(out / "compare.png", boards)


def run(base, out, reverse):
    start = monotonic()
    out.mkdir()
    baseline = checked_json(base / BASELINE / "results.json", BASELINE_SHA)
    cases, states = build_inputs(base, baseline)
    cache, predictions = {}, {}
    for name in sorted(cases, reverse=reverse):
        record = cases[name]
        target = record["target"]
        outputs, _ = render(target=target, reference=target, baseline=255 - target, cache=cache)
        for frame in outputs.values():
            np.testing.assert_array_equal(frame, target)
        predictions[name] = {}
        for phase, reference in record["states"].items():
            frames, info = render(target, record["baseline"][phase], reference, cache)
            predictions[name][phase] = {"analysis": info, "outputs": {
                method: save(out / f"{name}-{phase}-{method}.png", image) for method, image in frames.items()
            }}
    json_to(out / "predictions.json", predictions)
    result, sheet = evaluate(base, out, cases, states, predictions)
    json_to(out / "evidence.json", {"cases": result, "board_sha256": sheet, "baseline": BASELINE_SHA})
    print(f"Completed in {monotonic() - start:.2f} seconds", flush=True)


if __name__ == "__main__":
    parser = ArgumentParser(description=__doc__)
    parser.add_argument("base", type=Path)
    parser.add_argument("output", type=Path)
    parser.add_argument("--reverse", action="store_true")
    args = parser.parse_args()
    run(args.base, args.output, args.reverse)
