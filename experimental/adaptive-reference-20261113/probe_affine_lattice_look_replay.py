"""Compare edge-regularized LUTs with and without an affine trend."""

import argparse
from pathlib import Path
from time import monotonic

import numpy as np
from PIL import Image
from scipy import sparse
from scipy.sparse.linalg import lsmr
from scipy.spatial import cKDTree

from probe_global_warm_light_look_overlap import LIGHTS, ROLES, score
from probe_native_portrait_lattice import grid_regularizer, grid_weights, palette
from probe_target_lamp_crossed_look import (
    FAMILIES, TARGET_LAMPS, added_endpoints, mean_rgb_error,
)
from probe_target_mirror_chroma import checked_json, checked_rgb, digest, json_to, panel, save
from reference_color_app.contracts import Mapping
from reference_color_app.lut import apply_mapping
from spatial_render import finish_spatial


INPUTS_SHA = "e050a7f9b95283f3149fe58060ca3fd49f0548d849d41ee434c0521657f587af"
REPLAYS_SHA = "8bde410c613a34791d0e445b0dd5737b48fc413c9c9ebfeec83c439255c4efa5"
RESULTS_SHA = "f318afbc633fb95c8c1c178f14e8e12c234255440ae0badde8c59c904e17d324"
SAMPLE_COUNT = 4096
TIME_LIMIT = 240
ARMS = ("lattice", "affine_lattice")
COVERAGE_DISTANCE = 12.0
STRENGTH = .8


def check_time(start):
    if monotonic() - start > TIME_LIMIT:
        raise TimeoutError("Exceeded affine-lattice comparison time budget")


def sample_indices(shape):
    y, x = np.ogrid[:shape[0], :shape[1]]
    checker = ((x//16 + y//16) % 2 == 0).ravel()
    result = []
    for mask in (checker, ~checker):
        indices = np.flatnonzero(mask)
        if len(indices) < SAMPLE_COUNT:
            raise ValueError("Insufficient checkerboard pixels")
        result.append(indices[np.linspace(0, len(indices)-1, SAMPLE_COUNT, dtype=np.int64)])
    return checker, *result


def affine_design(rgb):
    return np.column_stack((np.ones(len(rgb)), rgb - .5))


def solve_mapping(before, after, use_affine):
    first, second = before / 255., after / 255.
    matrix = grid_weights(first)
    trend = affine_design(first)
    penalty = grid_regularizer()
    weights, correction = [], []
    for channel in range(3):
        usable = (after[:, channel] > 2) & (after[:, channel] < 253)
        changes = (second - first)[usable, channel]
        prior = np.zeros(trend.shape[1])
        if use_affine:
            prior, _, rank, _ = np.linalg.lstsq(trend[usable], changes, rcond=None)
            if rank != trend.shape[1]:
                raise ValueError("Affine trend is underdetermined")
        system = sparse.vstack((matrix[usable], penalty), format="csr")
        response = np.r_[changes - trend[usable] @ prior, np.zeros(penalty.shape[0])]
        solved = lsmr(system, response, atol=1e-8, btol=1e-8, maxiter=500)
        if solved[1] not in (0, 1, 2):
            raise ValueError(f"Lattice solver did not converge: {solved[1]}")
        weights.append(prior)
        correction.append(solved[0])
    side = np.linspace(0, 1, 64)
    points = np.stack(np.meshgrid(side, side, side, indexing="ij"), axis=-1)
    flat = points.reshape(-1, 3)
    delta = affine_design(flat) @ np.stack(weights, axis=1)
    delta += grid_weights(flat) @ np.stack(correction, axis=1)
    graded = np.clip(points + delta.reshape(points.shape), 0, 1)
    return Mapping(np.stack((.2 * points + .8 * graded, graded)).astype(np.float32), {})


def render(original, colors, index, mapping):
    values = apply_mapping(colors.reshape(1, -1, 3), mapping, 1).reshape(-1, 3)
    return finish_spatial(original, values[index].reshape(original.shape), STRENGTH)


def controls():
    axis = np.arange(32, 225, 32, dtype=np.uint8)
    data = np.stack(np.meshgrid(axis, axis, axis, indexing="ij"), axis=-1).reshape(-1, 3)
    altered = data.astype(np.int16)
    altered[:, 0] += altered[:, 0] // 8 - 10
    altered = altered.astype(np.uint8)
    # Fit only the lower part of the red axis so the control checks unseen colors.
    fit = data[:, 0] < 160
    test = data[~fit].reshape(1, -1, 3)
    result = {}
    for arm in ARMS:
        affine = arm == "affine_lattice"
        output = apply_mapping(test, solve_mapping(data[fit], altered[fit], affine), 1)
        error = np.abs(output.reshape(-1, 3).astype(np.int16) - altered[~fit])
        result[arm] = {"unseen_max": int(error.max())}
    if result["affine_lattice"]["unseen_max"] > 1:
        raise ValueError("Linear extrapolation control failed")
    for arm in ARMS:
        same = apply_mapping(test, solve_mapping(data[fit], data[fit], arm == "affine_lattice"), 1)
        if not np.array_equal(same, test):
            raise ValueError(f"Identity LUT control failed for {arm}")
    return result


def load_case(parent, family, receipt):
    source = parent / "input" / family
    references = {
        role: checked_rgb(source / f"ref-{role}.png", receipt["reference"][role])
        for role in ROLES
    }
    targets = {
        lamp: checked_rgb(source / f"{lamp}.png", receipt["target"][lamp]["png"])
        for lamp in TARGET_LAMPS
    }
    return references, targets


def render_group(parent, folder, family, receipt, reverse, started):
    references, targets = load_case(parent, family, receipt)
    target_palettes = {role: palette(rgb) for role, rgb in targets.items()}
    inputs, artifacts, coverage = {}, {}, {}
    folder.mkdir()
    for lamp in reversed(LIGHTS) if reverse else LIGHTS:
        before, after = (references[f"{lamp}-{mode}"] for mode in ("off", "on"))
        training, picked, holdout = sample_indices(before.shape)
        first, second = before.reshape(-1, 3), after.reshape(-1, 3)
        fit_source = first[picked]
        trees = {
            "sample": cKDTree(np.unique(fit_source, axis=0)),
            "native": cKDTree(palette(first[training].reshape(1, -1, 3))[0]),
        }
        coverage[lamp] = {
            role: {name: tree.query(colors)[0][indices].reshape(targets[role].shape[:2])
                   for name, tree in trees.items()}
            for role, (colors, indices) in target_palettes.items()
        }
        inputs[lamp], artifacts[lamp] = {}, {}
        for arm in reversed(ARMS) if reverse else ARMS:
            check_time(started)
            mapping = solve_mapping(fit_source, second[picked], arm == "affine_lattice")
            validation = apply_mapping(first[holdout].reshape(1, -1, 3), mapping, 1).reshape(-1, 3)
            error = np.abs(validation.astype(np.int16) - second[holdout]).mean()
            inputs[lamp][arm] = {"holdout_mae": float(error), "admitted": bool(error <= 3)}
            if error > 3:
                continue
            artifacts[lamp][arm] = {
                role: save(folder / f"{role}-{lamp}-{arm}.png",
                           render(target, *target_palettes[role], mapping))
                for role, target in targets.items()
            }
    return targets, coverage, inputs, artifacts


def coverage_metrics(output, expected, area, distance):
    values = distance[area]
    error = np.abs(np.subtract(output[area], expected[area], dtype=np.int16)).mean(axis=-1)
    far = values > COVERAGE_DISTANCE
    return {
        "exact_fraction": float((values == 0).mean()), "distance_p50": float(np.median(values)),
        "far_fraction": float(far.mean()),
        "near_mae": float(error[~far].mean()) if (~far).any() else None,
        "far_mae": float(error[far].mean()) if far.any() else None,
    }


def grade(parent, folder, family, assets, masks, old_results, old_predictions):
    targets, coverage, _, artifacts = assets
    all_scores, visual = {}, {}
    for role, original in targets.items():
        case = f"{family}/{role}"
        old = old_results["cases"][case]
        expected = checked_rgb(parent / "offline" / case / "expected.png", old["expected"])
        scores, images = {}, {}
        for arm in ("cubic", *ARMS):
            frames = {f"{lamp}-off": original for lamp in LIGHTS}
            for lamp in LIGHTS:
                if arm == "cubic":
                    dirname = parent / "offline" / case
                    filename = f"paired-{lamp}-on.png"
                    sha = old_predictions[case][f"{lamp}-on"]["paired"]
                else:
                    dirname, filename = folder, f"{role}-{lamp}-{arm}.png"
                    sha = artifacts[lamp].get(arm, {}).get(role)
                if sha:
                    frames[f"{lamp}-on"] = checked_rgb(dirname / filename, sha)
            if len(frames) < len(ROLES):
                scores[arm] = {"complete": False, "passed": False}
                continue
            images[arm] = frames
            zones = score(original, expected, frames, masks)
            for zone, row in zones.items():
                area = masks[zone]
                row["mean_error"] = {
                    lamp: mean_rgb_error(frames[f"{lamp}-on"], expected, area).tolist()
                    for lamp in LIGHTS
                }
                row["endpoints"] = {
                    lamp: added_endpoints(original, frames[f"{lamp}-on"], area) for lamp in LIGHTS
                }
                row["coverage"] = {
                    lamp: {name: coverage_metrics(frames[f"{lamp}-on"], expected, area, dist)
                           for name, dist in coverage[lamp][role].items()} for lamp in LIGHTS
                }
                row["passed"] = row["passed"] and all(
                    view["on_matches_authored_mae"] <= 3 for view in row["lights"].values()
                )
            scores[arm] = {"complete": True, "areas": zones,
                           "passed": all(row["passed"] for row in zones.values())}
        all_scores[role] = scores
        visual[role] = {"original": original, "expected": expected, **{
            arm: frames["base-on"] for arm, frames in images.items()
        }}
    return all_scores, visual


def assess(scores):
    before, after = (scores[state] for state in TARGET_LAMPS)
    results = {}
    for arm in ("cubic", *ARMS):
        first, second = before[arm], after[arm]
        if not (first["complete"] and second["complete"]):
            results[arm] = {"passed": False}
            continue
        maximum = max(
            float(np.abs(np.array(right["mean_error"][lamp]) - left["mean_error"][lamp]).mean())
            for zone, left in first["areas"].items()
            for right in [second["areas"][zone]]
            for lamp in LIGHTS
        )
        regressions = []
        for target in TARGET_LAMPS:
            current = scores[target][arm]["areas"]
            cubic = scores[target]["cubic"]["areas"]
            for zone, base in cubic.items():
                row = current[zone]
                if base["passed"] and (not row["passed"] or any(
                        row["endpoints"][lamp] - base["endpoints"][lamp] > .02 for lamp in LIGHTS)):
                    regressions.append(f"{target}/{zone}")
        results[arm] = {
            "max_target_light_error": maximum, "regressions": regressions,
            "passed": bool(first["passed"] and second["passed"] and maximum <= 3 and not regressions),
        }
    return results


def run(parent, output, reverse):
    started = monotonic()
    receipts = checked_json(parent / "inputs.json", INPUTS_SHA)
    control = controls()
    output.mkdir()
    assets = {
        family: render_group(parent, output / family, family, receipts[family], reverse, started)
        for family in (reversed(FAMILIES) if reverse else FAMILIES)
    }
    json_to(output / "renders.json", {
        family: {"fit": bundle[2], "files": bundle[3]} for family, bundle in sorted(assets.items())
    })
    old = checked_json(parent / "results.json", RESULTS_SHA)
    original_predictions = checked_json(parent / "replays.json", REPLAYS_SHA)
    groups = {}
    for family, bundle in sorted(assets.items()):
        masks = {}
        for zone, sha in receipts[family]["regions"].items():
            path = parent / "input" / family / f"region-{zone}.png"
            if digest(path) != sha:
                raise ValueError("Changed scoring region")
            with Image.open(path) as image:
                masks[zone] = np.asarray(image) == 255
        folder = output / family
        scores, tiles = grade(parent, folder, family, bundle, masks, old, original_predictions)
        groups[family] = {
            "scores": scores, "verdicts": assess(scores), "panel": panel(folder / "compare.png", tiles),
        }
        print(family, groups[family]["verdicts"], flush=True)
        check_time(started)
    final = groups["gros"]["scores"]["target-relit"]
    improvement = None
    if final["affine_lattice"]["complete"]:
        improvement = float(final["cubic"]["areas"]["cheek_right"]["lights"]["base"]["on_matches_authored_mae"]
                          - final["affine_lattice"]["areas"]["cheek_right"]["lights"]["base"]["on_matches_authored_mae"])
    script = Path(__file__)
    json_to(output / "results.json", {
        "control": control, "groups": groups, "gros_right_cheek_improvement": improvement,
        "advance": bool(improvement is not None and improvement >= .5 and
                        all(group["verdicts"]["affine_lattice"]["passed"] for group in groups.values())),
        "driver": digest(script), "protocol": digest(script.with_name("affine-lattice-look-replay-protocol.md")),
    })
    print(f"Elapsed: {monotonic()-started:.2f} seconds", flush=True)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("parent", type=Path)
    parser.add_argument("output", type=Path)
    parser.add_argument("--reverse", action="store_true")
    args = parser.parse_args()
    run(args.parent.absolute(), args.output.absolute(), args.reverse)
