
"""Isolate film grain in an offline exact-RGB bound and directed replay."""
from argparse import ArgumentParser
import json
from pathlib import Path

import numpy as np

from probe_commons_authored_portrait_replay import admit, pixels, replay
from probe_lumiere_exposure_coverage import BASE_SHA, fixed_json
from probe_lumiere_portrait_stocks import REGIONS, STATES, STOCKS, text_digest
from probe_lutbench_shared_look_coverage import measure
from probe_rawmakase_warm_portraits import areas_for
from probe_signature_portrait_opposed_grades import passed_image
from probe_target_mirror_chroma import digest, json_to, panel, save
from probe_warmth_development_workbench import STRENGTH, Picture
from spatial_render import finish_spatial


PROTOCOL = Path(__file__).with_name("lumiere-grain-color-bound-protocol.md")
MIN_CODE_PIXELS = 8
MIN_TARGET_COVERAGE = .10


def read_receipt(source):
    return json.loads((source / "receipt.json").read_bytes())


def image(source, photo, stock, receipt):
    row = receipt["photos"][photo][stock]
    return pixels(Picture(source / row["file"], row["sha256"]))


def preflight(old_root, new_root, parent):
    old, new = read_receipt(old_root), read_receipt(new_root)
    if old["tool"] != new["tool"] or old["source"] != new["source"]:
        raise ValueError("Source or native renderer differs")
    fixed = parent["inputs"]
    if old["tool"] != fixed["tool"] or old["source"] != fixed["raw"]:
        raise ValueError("Source differs from the previous benchmark")
    if set(old["photos"]) != {"home", "statue"} or old["photos"].keys() != new["photos"].keys():
        raise ValueError("Unexpected camera pair")
    registered = {}
    for photo, rows in old["photos"].items():
        if set(rows) != set(STATES) or rows.keys() != new["photos"][photo].keys():
            raise ValueError(f"Unexpected film states for {photo}")
        for stock, src in rows.items():
            off = new["photos"][photo][stock]
            if src["sha256"] != fixed["images"][photo][stock] or src["state"]["grainAmount"] != 1:
                raise ValueError("Unexpected archived state")
            if {**src["state"], "grainAmount": 0} != off["state"]:
                raise ValueError(f"More than grain changed: {photo}/{stock}")
            if (src["width"], src["height"]) != (off["width"], off["height"]):
                raise ValueError(f"Render dimensions changed: {photo}/{stock}")
        old_clean = image(old_root, photo, "clean", old)
        new_clean = image(new_root, photo, "clean", new)
        np.testing.assert_array_equal(old_clean, new_clean)
        registered[photo] = {}
        for stock in STOCKS:
            new_grade = image(new_root, photo, stock, new)
            alignment, accepted = admit(new_clean, new_grade)
            registered[photo][stock] = {"passed": accepted, "geometry": alignment}
            if not accepted:
                raise ValueError(f"Grainless render not registered: {photo}/{stock}")
    return old, new, registered


def pack(rgb):
    r, g, b = np.moveaxis(rgb.astype(np.uint32), -1, 0)
    return (r << 16) | (g << 8) | b


def median_table(codes, desired):
    colors, inverse, counts = np.unique(codes, return_inverse=True, return_counts=True)
    starts = np.cumsum(counts) - counts
    median_indices = starts + (counts - 1) // 2
    values = []
    for channel in desired.T:
        order = np.lexsort((channel, codes))
        values.append(channel[order[median_indices]])
    return colors, inverse, counts, np.stack(values, axis=1)


def lower_bound(codes, truth):
    _, inv, counts, medians = median_table(codes, truth)
    best = medians[inv]
    repeated = counts[inv] > 1
    loss = np.abs(best.astype(np.int16) - truth)
    metrics = {"pixels": len(codes), "distinct_codes": len(counts), "repeated_pixels": int(repeated.sum()),
               "full_mae": float(loss.mean()),
               "repeated_mae": float(loss[repeated].mean()) if repeated.any() else None}
    return metrics, best


def matched_regions(target_codes, target_truth, reference_table):
    colors, _, counts, medians = median_table(target_codes, target_truth)
    other_colors, _, other_counts, other_medians = reference_table
    common, i, j = np.intersect1d(colors, other_colors, assume_unique=True, return_indices=True)
    qualified = (counts[i] >= MIN_CODE_PIXELS) & (other_counts[j] >= MIN_CODE_PIXELS)
    a, b = i[qualified], j[qualified]
    cover = int(counts[a].sum())
    weighted = None
    if cover:
        difference = np.abs(medians[a].astype(np.int16) - other_medians[b]).mean(axis=1)
        weighted = float(np.average(difference, weights=counts[a]))
    ratio = cover / len(target_codes)
    return {"shared_codes": len(common), "qualified_codes": int(qualified.sum()), "covered_pixels": cover,
            "target_coverage": ratio, "supported": ratio >= MIN_TARGET_COVERAGE,
            "weighted_median_difference": weighted}


def fit(new_root, out, receipt, reverse):
    names = sorted(receipt["photos"], reverse=reverse)
    output = {}
    for target, ref in zip(names, reversed(names), strict=True):
        original = image(new_root, target, "clean", receipt)
        reference = image(new_root, ref, "clean", receipt)
        for stock in sorted(STOCKS, reverse=reverse):
            key = f"{target}-from-{ref}-{stock}"
            projected, audit = replay(reference, image(new_root, ref, stock, receipt), original)
            output[key] = {"fit": audit}
            if projected is not None:
                path = out / f"{key}-replay.png"
                output[key].update({"file": path.name, "sha256": save(path, projected)})
    json_to(out / "predictions.json", dict(sorted(output.items())))


def grade(old_root, new_root, parent, out):
    receipts = {"grain": read_receipt(old_root), "no_grain": read_receipt(new_root)}
    roots = {"grain": old_root, "no_grain": new_root}
    predictions = json.loads((out / "predictions.json").read_bytes())
    bounds = json.loads(REGIONS.read_bytes())
    rows, boards = {}, {}
    for key, predicted in predictions.items():
        target, _, ref, stock = key.split("-")
        original = image(new_root, target, "clean", receipts["no_grain"])
        original_colors = pack(original)
        ref_original = image(new_root, ref, "clean", receipts["no_grain"])
        reference_codes = pack(ref_original).ravel()
        masks = areas_for(original, bounds[target])
        current = {"old_score": parent["states"][key]["paired_diagnostic"], "new_fit": predicted}
        for arm, receipt in receipts.items():
            root = roots[arm]
            truth = finish_spatial(original, image(root, target, stock, receipt), STRENGTH)
            ref_edited = image(root, ref, stock, receipt)
            reference_truth = finish_spatial(ref_original, ref_edited, STRENGTH)
            reference_table = median_table(reference_codes, reference_truth.reshape(-1, 3))
            regions = {}
            for zone, mask in masks.items():
                keys = original_colors[mask]
                desired = truth[mask]
                if len(keys) < 64:
                    regions[zone] = {"available": False, "pixels": len(keys)}
                    continue
                bound, _ = lower_bound(keys, desired)
                alignment = matched_regions(keys, desired, reference_table)
                regions[zone] = {"available": True, "within_target_bound": bound, "cross_scene": alignment}
            _, best = lower_bound(original_colors.ravel(), truth.reshape(-1, 3))
            oracle = best.reshape(truth.shape)
            name = out / f"{key}-{arm}-oracle.png"
            current[arm] = {"regions": regions, "oracle_sha256": save(name, oracle)}
            if arm == "no_grain":
                board = {"original": original, "reference": ref_edited}
                if "file" in predicted:
                    frame = pixels(Picture(out / predicted["file"], predicted["sha256"]))
                    scores = {zone: measure(frame, original, truth, mask) for zone, mask in masks.items()}
                    current["new_scores"] = {"regions": scores, "passed": passed_image(scores)}
                    board["replay"] = frame
                board.update({"exact_rgb_oracle": oracle, "expected": truth})
                boards[key] = board
        rows[key] = current
    json_to(out / "results.json", {"cases": rows, "prediction_sha256": digest(out / "predictions.json"),
                                  "parent_sha256": BASE_SHA, "protocol_sha256": text_digest(PROTOCOL),
                                  "region_sha256": text_digest(REGIONS),
                                  "panel_sha256": panel(out / "compare.png", boards)})


def main():
    parser = ArgumentParser(description=__doc__)
    parser.add_argument("stage", choices=("fit", "score"))
    parser.add_argument("with_grain", type=Path)
    parser.add_argument("without_grain", type=Path)
    parser.add_argument("previous", type=Path)
    parser.add_argument("output", type=Path)
    parser.add_argument("--reverse", action="store_true")
    args = parser.parse_args()
    parent = fixed_json(args.previous / "results.json", BASE_SHA)
    if args.stage == "fit":
        args.output.mkdir()
        _, receipt, geometry = preflight(args.with_grain, args.without_grain, parent)
        json_to(args.output / "admission.json", geometry)
        fit(args.without_grain, args.output, receipt, args.reverse)
    else:
        grade(args.with_grain, args.without_grain, parent, args.output)


if __name__ == "__main__":
    main()
