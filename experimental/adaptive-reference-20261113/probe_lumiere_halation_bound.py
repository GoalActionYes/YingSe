
"""Check whether removing Lumière halation resolves grainless replay differences."""
from argparse import ArgumentParser
import json
from pathlib import Path

import numpy as np

from probe_commons_authored_portrait_replay import admit, pixels
from probe_lumiere_exposure_coverage import fixed_json
from probe_lumiere_grain_color_bound import fit, image, matched_regions, lower_bound, median_table, pack, read_receipt
from probe_lumiere_portrait_stocks import REGIONS, STATES, STOCKS, text_digest
from probe_lutbench_shared_look_coverage import measure
from probe_rawmakase_warm_portraits import areas_for
from probe_signature_portrait_opposed_grades import passed_image
from probe_target_mirror_chroma import digest, json_to, panel, save
from probe_warmth_development_workbench import STRENGTH, Picture
from spatial_render import finish_spatial


PROTOCOL = Path(__file__).with_name("lumiere-halation-bound-protocol.md")
PARENT_SHA = "baa0df76a20da2b2333b200468def3ecc95b0f208991ef7abe58ada264a47bbf"


def preflight(control_dir, candidate_dir, output):
    baseline, modified = read_receipt(control_dir), read_receipt(candidate_dir)
    if baseline["tool"] != modified["tool"] or baseline["source"] != modified["source"]:
        raise ValueError("Renderer or original raw changed")
    if set(baseline["photos"]) != {"home", "statue"} or baseline["photos"].keys() != modified["photos"].keys():
        raise ValueError("Missing source photos")
    alignment, sources = {}, {}
    for name, rows in baseline["photos"].items():
        if set(rows) != set(STATES) or rows.keys() != modified["photos"][name].keys():
            raise ValueError(f"Missing photo states: {name}")
        original = image(control_dir, name, "clean", baseline)
        candidate_clean = image(candidate_dir, name, "clean", modified)
        np.testing.assert_array_equal(original, candidate_clean)
        alignment[name], sources[name] = {}, {}
        for stock, old in rows.items():
            new = modified["photos"][name][stock]
            if old["state"]["grainAmount"] != 0 or old["state"]["halation"] != 1:
                raise ValueError("Baseline must be grainless with standard halation")
            if new["state"] != {**old["state"], "halation": 0}:
                raise ValueError(f"Changed settings beyond halation: {name}/{stock}")
            if (old["width"], old["height"]) != (new["width"], new["height"]):
                raise ValueError("Unexpected render size")
            sources[name][stock] = [old["sha256"], new["sha256"]]
            if stock == "clean":
                continue
            before = image(control_dir, name, stock, baseline)
            after = image(candidate_dir, name, stock, modified)
            info, accepted = admit(candidate_clean, after)
            if not accepted:
                raise ValueError(f"Image alignment failed: {name}/{stock}")
            alignment[name][stock] = {"admitted": accepted, "geometry": info, "grain_off_verified": True,
                                      "native_changes": int(np.count_nonzero((before != after).any(axis=-1)))}
    json_to(output / "admission.json", {"geometry": alignment, "sources": sources})
    return modified


def summary(control_dir, candidate_dir, parent, output):
    refs = {"old": read_receipt(control_dir), "new": read_receipt(candidate_dir)}
    predictions = json.loads((output / "predictions.json").read_bytes())
    bounds = json.loads(REGIONS.read_bytes())
    cases, boards = {}, {}
    for key, pred in predictions.items():
        target, _, ref, stock = key.split("-")
        original = image(candidate_dir, target, "clean", refs["new"])
        reference = image(candidate_dir, ref, "clean", refs["new"])
        old_image = image(control_dir, target, stock, refs["old"])
        new_image = image(candidate_dir, target, stock, refs["new"])
        old_truth, new_truth = [finish_spatial(original, frame, STRENGTH) for frame in (old_image, new_image)]
        ref_edit = image(candidate_dir, ref, stock, refs["new"])
        reference_table = median_table(pack(reference).ravel(),
                                       finish_spatial(reference, ref_edit, STRENGTH).reshape(-1, 3))
        masks = areas_for(original, bounds[target])
        colors = pack(original)
        actual = pixels(Picture(output / pred["file"], pred["sha256"])) if "file" in pred else None
        case = {"fit": pred, "previous": parent["cases"][key]["new_scores"], "regions": {}}
        for zone, area in masks.items():
            row = {"pixels": int(area.sum())}
            case["regions"][zone] = row
            if row["pixels"] < 64:
                continue
            keys, truth = colors[area], new_truth[area]
            delta = np.abs(truth.astype(np.int16) - old_truth[area])
            match = matched_regions(keys, truth, reference_table)
            before = parent["cases"][key]["no_grain"]["regions"][zone]["cross_scene"]
            if match["covered_pixels"] != before["covered_pixels"] or match["qualified_codes"] != before["qualified_codes"]:
                raise ValueError("Intervention changed exact input color support")
            bound, _ = lower_bound(keys, truth)
            row.update({"native_mae_at_80pct": float(delta.mean()),
                        "native_p95_at_80pct": float(np.quantile(delta, .95)),
                        "native_nonidentical_pixels": int((delta != 0).any(axis=1).sum()),
                        "old_median_difference": before["weighted_median_difference"],
                        "new_cross_scene": match, "new_within_target_bound": bound})
        board = {"original": original, "reference": ref_edit}
        if actual is not None:
            values = {zone: measure(actual, original, new_truth, area) for zone, area in masks.items()}
            case["replay"] = {"pass": passed_image(values), "regions": values}
            board["no_halation_replay"] = actual
        board.update({"halation_off_expected": new_truth, "halation_on_expected": old_truth})
        boards[key] = board
        cases[key] = case
    json_to(output / "results.json", {"parent_sha256": PARENT_SHA, "protocol_sha256": text_digest(PROTOCOL),
                                     "regions_sha256": text_digest(REGIONS),
                                     "predictions_sha256": digest(output / "predictions.json"),
                                     "admission_sha256": digest(output / "admission.json"),
                                     "panel_sha256": panel(output / "compare.png", boards), "cases": cases})


def main():
    parser = ArgumentParser(description=__doc__)
    parser.add_argument("stage", choices=("fit", "score"))
    parser.add_argument("control", type=Path)
    parser.add_argument("candidate", type=Path)
    parser.add_argument("previous", type=Path)
    parser.add_argument("out", type=Path)
    parser.add_argument("--reverse", action="store_true")
    args = parser.parse_args()
    parent = fixed_json(args.previous / "results.json", PARENT_SHA)
    if args.stage == "fit":
        args.out.mkdir()
        receipt = preflight(args.control, args.candidate, args.out)
        fit(args.candidate, args.out, receipt, args.reverse)
    else:
        summary(args.control, args.candidate, parent, args.out)


if __name__ == "__main__":
    main()
