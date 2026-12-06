"""Fit one saturation operator using reference pairs, then replay on other subjects."""

from argparse import ArgumentParser
from pathlib import Path
from time import monotonic

import numpy as np
from scipy.optimize import minimize_scalar

from probe_canon_authored_cross_scene import reference_pairs
from probe_lutbench_shared_look_coverage import measure
from probe_orange_saturation_relative import PHASES, REGIONS, REGION_PATH, prepare
from probe_rawmakase_warm_portraits import areas_for
from probe_signature_portrait_opposed_grades import passed_image
from probe_target_mirror_chroma import checked_json, checked_rgb, digest, json_to, panel, save
from probe_warmth_development_workbench import STRENGTH, read_export
from reference_color_app.adjustments import COLORS
from spatial_render import finish_spatial


ARCHIVE = "orange-saturation-relative-20261206-a"
ARCHIVE_SHA = "14299114f44a4064c1ac0afda4975b41b06728433ceb08ce2398021f871bc190"
MODES = (*COLORS, "global")


def apply(frame, mode, amount):
    settings = ({"basic": {"saturation": amount}} if mode == "global"
                else {"hsl": {mode: [0, amount, 0]}})
    return finish_spatial(frame, frame, 0, settings)


def error(first, second):
    return float(np.abs(first.astype(np.int16) - second).mean())


def search(before, after, mode):
    def loss(amount):
        return error(apply(before, mode, amount), after)

    choices = [(loss(amount), abs(amount), amount) for amount in range(-100, 101, 10)]
    center = min(choices)[2]
    optimum = minimize_scalar(loss, bounds=(max(-100, center - 10), min(100, center + 10)),
                              method="bounded", options={"xatol": .05, "maxiter": 36})
    amount = float(optimum.x)
    loss_value, _, amount = min(*choices, (float(optimum.fun), abs(amount), amount))
    return {"mode": mode, "amount": amount, "fit_mae": loss_value}


def fit(before, after):
    if before.shape != after.shape:
        raise ValueError("Reference pair dimensions differ")
    if np.array_equal(before, after):
        return {"kind": "identity", "holdout_mae": 0.}
    height, width = before.shape[:2]
    train = (np.arange(height)[:, None] // 16 + np.arange(width)[None, :] // 16) % 2 == 0
    in_before, in_after = before[train], after[train]
    sample = np.linspace(0, len(in_before) - 1, min(4096, len(in_before)), dtype=int)
    results = [search(in_before[None, sample], in_after[None, sample], mode) for mode in MODES]
    best = min(results, key=lambda row: (row["fit_mae"], abs(row["amount"])))
    held_before, held_after = before[None, ~train], after[None, ~train]
    residual = np.abs(held_before.astype(np.int16) - held_after)
    changed = int(np.any(residual > 2, axis=-1).sum())
    identical_mae = float(residual.mean())
    held_mae = error(apply(held_before, best["mode"], best["amount"]), held_after)
    accepted = changed >= 64 and held_mae <= min(.5, .25 * identical_mae)
    return {**best, "kind": "edit" if accepted else "reject", "holdout_mae": held_mae,
            "holdout_pixels": len(held_before[0]), "changed_pixels": changed,
            "identity_mae": identical_mae, "fit_candidates": results}


def render(original, selected):
    if selected["kind"] != "edit":
        return original
    return finish_spatial(original, apply(original, selected["mode"], selected["amount"]), STRENGTH)


def read_reference(archive, name, phase):
    path = archive / f"input-{name}-{phase}.png"
    return checked_rgb(path, digest(path))


def predict(base, archive, out, names):
    selected = {}
    for donor in names:
        before = read_reference(archive, donor, "off")
        selected[donor] = {phase: fit(before, read_reference(archive, donor, phase)) for phase in PHASES}
    authored = {name: fit(pair["unchanged"], pair["authored"]) for name, pair in reference_pairs(base)}
    renders = {}
    for target in names:
        original = read_reference(archive, target, "off")
        for donor in names:
            if donor == target:
                continue
            for phase, decision in selected[donor].items():
                label = f"{target}-from-{donor}-{phase}"
                renders[label] = save(out / f"{label}.png", render(original, decision))
    return selected, authored, renders


def score(out, archive, old, exports, selected, renders, frames):
    bounds = checked_json(REGION_PATH, REGIONS)
    development, boards = {}, {}
    for target in sorted(frames):
        original = frames[target]["off"]
        regions = areas_for(original, bounds[target])
        expected = {phase: finish_spatial(original, frame, STRENGTH) for phase, frame in frames[target].items()}
        for donor in sorted(set(frames) - {target}):
            development[f"{target}-from-{donor}"] = result = {}
            keep = checked_rgb(out / f"{target}-from-{donor}-off.png", renders[f"{target}-from-{donor}-off"])
            for phase in PHASES:
                key = f"{donor}-{phase}"
                label = f"{target}-from-{key}"
                predicted = checked_rgb(out / f"{label}.png", renders[label])
                scores = {name: measure(predicted, original, expected[phase], region)
                          for name, region in regions.items()}
                row = {"absolute": scores, "image_pass": passed_image(scores),
                       "reference_accepted": selected[donor][phase]["kind"] != "reject"}
                if phase != "off":
                    row["change"] = {name: measure(predicted, original, expected[phase], region, keep)
                                     for name, region in regions.items()}
                    row["joint_skin"] = all(passed_image({"skin": values["skin"]})
                                            for values in (scores, row["change"]))
                    row["skin_active"] = (scores["skin"].get("expected_change") or 0.) >= 1
                    earlier = old["predictions"][target][key]["known-pair"]["png"]
                    thirteen = exports["13"]["outputs"][target][key]["output"]
                    boards[label] = {
                        "input": original, "13": read_export(archive / "13/cases" / target / f"{key}.png",
                                                            thirteen, original.shape),
                        "cubic": checked_rgb(archive / f"{target}-{key}-known-pair.png", earlier),
                        "one control": predicted, "desired": expected[phase],
                    }
                result[phase] = row
            result["joint"] = all(row["image_pass"] and row["reference_accepted"] for row in result.values())
    return development, panel(out / "compare.png", boards)


def run(base, out, reverse):
    start = monotonic()
    archive = base / ARCHIVE
    old = checked_json(archive / "evidence.json", ARCHIVE_SHA)
    out.mkdir()
    names = sorted(old["cases"], reverse=reverse)
    selected, authored, renders = predict(base, archive, out, names)
    json_to(out / "predictions.json", {"reference_fits": selected, "authored_controls": authored, "png": renders})
    _, frames = prepare(base, archive, reverse, reuse=True)
    import json
    exports = json.loads((archive / "exports.json").read_bytes())
    cases, board_sha = score(out, archive, old, exports, selected, renders, frames)
    json_to(out / "evidence.json", {"cases": cases, "board_sha256": board_sha,
                                   "prior_evidence_sha256": ARCHIVE_SHA, "regions_sha256": REGIONS})
    print(f"{sum(case['joint'] for case in cases.values())}/{len(cases)} full comparisons; "
          f"{sum(row['kind'] == 'reject' for row in authored.values())}/{len(authored)} author edits rejected; "
          f"{monotonic() - start:.2f} seconds", flush=True)


if __name__ == "__main__":
    parser = ArgumentParser(description=__doc__)
    parser.add_argument("base", type=Path)
    parser.add_argument("output", type=Path)
    parser.add_argument("--reverse", action="store_true")
    args = parser.parse_args()
    run(args.base, args.output, args.reverse)
