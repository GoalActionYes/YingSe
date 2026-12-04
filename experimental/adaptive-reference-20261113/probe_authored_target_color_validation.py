"""Test color-dependent admission without inspecting the target's expected edit."""

from argparse import ArgumentParser
import json
from pathlib import Path

import numpy as np

from probe_aligned_cubic_pilot import cubic_mapping, learn
from probe_authored_portrait_axis_limits import cohort
from probe_authored_sparse_correspondence import SAMPLES, by_color
from probe_canon_authored_cross_scene import reference_pairs
from probe_signature_portrait_opposed_grades import passed_image
from probe_target_mirror_chroma import checked_rgb, json_to, panel
from probe_warmth_development_workbench import STRENGTH
from reference_color_app.lut import apply_mapping
from spatial_render import finish_spatial


def bins(pixels):
    channels = pixels.astype(np.int32) // 16
    return (channels[..., 0] * 256 + channels[..., 1] * 16 + channels[..., 2]).ravel()


def color_check(reference_bins, reference_errors, target_bins):
    samples = np.bincount(reference_bins, minlength=4096)
    errors = np.bincount(reference_bins, weights=reference_errors, minlength=4096)
    target_weight = np.bincount(target_bins, minlength=4096)
    has_data = samples >= 16
    good = has_data & (errors <= 3 * samples)
    unsupported = int(target_weight[~has_data].sum())
    inaccurate = int(target_weight[has_data & ~good].sum())
    return {"unsupported_fraction": unsupported / len(target_bins),
            "inaccurate_fraction": inaccurate / len(target_bins),
            "accepted": (unsupported + inaccurate) * 20 <= len(target_bins)}


def run(base, archived, output, reverse):
    reference = dict(reference_pairs(base))
    rows = list(cohort(base))
    previous = json.loads((archived / "evidence.json").read_bytes())["cases"]
    output.mkdir()
    results, images = {}, {}
    for name, target, desired_full, baseline, _, _ in rows[::(-1 if reverse else 1)]:
        before = reference[name]["unchanged"]
        yy, xx = np.indices(before.shape[:2])
        train = (xx // 16 + yy // 16) % 2 == 0
        eligible = np.flatnonzero(train)
        selections = {"full": None,
                      "spatial64": eligible[np.linspace(0, len(eligible), SAMPLES, endpoint=False, dtype=int)],
                      "colors64": by_color(before, eligible)}
        hold_colors = bins(before[~train])
        target_colors = bins(target)
        cases = {}
        for phase, after in reference[name].items():
            case = {}
            for arm, selection in selections.items():
                if selection is None:
                    parameters = learn(before, after, train.ravel())
                else:
                    colors = [image.reshape(-1, 3)[selection] for image in (before, after)]
                    parameters = learn(*colors, np.ones(SAMPLES, dtype=bool))
                if parameters is None:
                    raise ValueError(f"Archived renderer lost rank for {name} / {phase} / {arm}")
                mapping = cubic_mapping(parameters)
                errors = np.abs(apply_mapping(before, mapping, 1).astype(np.int16) - after)[~train].mean(axis=-1)
                gate = color_check(hold_colors, errors, target_colors)
                actual = finish_spatial(target, apply_mapping(target, mapping, 1), STRENGTH)
                old_row = previous[name][phase]
                expected = checked_rgb(archived / f"{name}-{phase}-{arm}.png", old_row["png_sha256"][arm])
                np.testing.assert_array_equal(actual, expected)
                np.testing.assert_allclose(errors.mean(), old_row["reference_fit"][arm]["held_mae"], atol=1e-12)
                if np.array_equal(before, after):
                    np.testing.assert_array_equal(actual, target)
                    gate = {**gate, "accepted": True, "identity": True}
                case[arm] = {**gate, "old_accepted": float(errors.mean()) <= 3,
                             "passed_target": passed_image(old_row["scores"][arm]),
                             "reference_mae": float(errors.mean())}
                if phase == "authored":
                    images[f"{name} {arm}"] = {"original": target, "13": baseline[phase], "replay": actual,
                                              "new gate": actual if gate["accepted"] else target,
                                              "desired": finish_spatial(target, desired_full, STRENGTH)}
            cases[phase] = case
        results[name] = cases
    for name, case in sorted(results.items()):
        print(name, case["authored"])
    board = panel(output / "compare.png", dict(sorted(images.items())))
    json_to(output / "evidence.json", {"color_bins": 4096, "min_held_samples": 16,
                                     "tolerance_rgb8": 3, "required_fraction": .95,
                                     "board_sha256": board, "cases": dict(sorted(results.items()))})


if __name__ == "__main__":
    parser = ArgumentParser(description=__doc__)
    parser.add_argument("base", type=Path)
    parser.add_argument("archived", type=Path)
    parser.add_argument("output", type=Path)
    parser.add_argument("--reverse", action="store_true")
    args = parser.parse_args()
    run(args.base, args.archived, args.output, args.reverse)
