"""Recheck frozen visual decisions, image identities and rendered outcomes offline."""
from argparse import ArgumentParser
from copy import deepcopy
from pathlib import Path

import numpy as np

from probe_global_warm_light_look_overlap import ROLES, cohorts
from probe_openstill_look_intake import apply_table, read_tables
from probe_shared_warm_look_shading_bend import FORMATS, measure
from probe_target_mirror_chroma import checked_json, checked_rgb, digest, json_to
from probe_vision_warmth_intent import EXPORTS, INPUTS, photo, scaled
from probe_vision_warmth_inversion import CYCLE_LIMIT
from probe_warmth_development_workbench import read_export


def run(base, pack, first, second, report):
    archive = base / "shared-warm-look-shading-bend-a"
    inputs = checked_json(archive / "inputs.json", INPUTS)
    exports = checked_json(archive / "exports.json", EXPORTS)
    fixtures = cohorts(base)
    tables, _, _ = read_tables(pack)
    lut = tables["golden-hour"]
    results = [checked_json(root / "results.json", digest(root / "results.json")) for root in (first, second)]
    comparable = deepcopy(results)
    records, reverse_records = [checked_json(root / "predictions.json", row.pop("prediction_sha256"))
                                for root, row in zip((first, second), comparable, strict=True)]
    if comparable[0] != comparable[1] or records != reverse_records:
        raise ValueError("Experiment reports differ between orders")
    result = results[0]
    pngs = {path.relative_to(first): digest(path) for path in first.rglob("*.png")}
    if pngs != {path.relative_to(second): digest(path) for path in second.rglob("*.png")}:
        raise ValueError("Images differ between orders")

    group_counts = {}
    for family, (_, _, original, masks, _) in fixtures.items():
        warm = apply_table(original, lut)
        for encoding in FORMATS:
            name = f"{family}/{encoding}"
            hits = {"on": 0, "off": 0, "fallback": 0, "correct": 0, "cycle_over_limit": 0}
            verified_outputs = {}
            for role in ROLES:
                stamp = inputs[family][encoding][role]["input"]
                image = photo(archive / "inputs" / family / encoding / f"{role}.{encoding}", stamp)
                decision = records[name]["states"][role]
                if decision["reference"] != stamp:
                    raise ValueError("Prediction used an unexpected reference identity")
                views = {part: checked_rgb(first / name / f"{role}-{part}.png", expected)
                         for part, expected in decision["input_views"].items()}
                np.testing.assert_array_equal(views["observed"], np.array(scaled(image)))
                check = np.abs(apply_table(views["reversed"], lut).astype(np.int16) - views["observed"]).mean()
                if check != decision["cycle_mae"]:
                    raise ValueError(f"Incorrect reversal cycle measurement: {name}/{role}")
                options = decision["orders"]
                if check > CYCLE_LIMIT:
                    if options:
                        raise ValueError("Invalid cycle reached model input")
                    action = "fallback"
                    hits["cycle_over_limit"] += 1
                else:
                    margins = [row["reversed"] - row["observed"] for row in options]
                    if len(margins) != 2 or margins != decision["margins"]:
                        raise ValueError("Reported margins do not match model readout")
                    if all(margin > 0 for margin in margins):
                        action = "on"
                    elif all(margin < 0 for margin in margins):
                        action = "off"
                    else:
                        action = "fallback"
                if action != decision["action"]:
                    raise ValueError(f"Choice disagrees with its scores: {name}/{role}")
                output = checked_rgb(first / name / f"{role}.png", decision["output_sha256"])
                if action == "fallback":
                    baseline = exports["outputs"][name][role]
                    expected = read_export(archive / "13" / "cases" / name / f"{role}.png", baseline["output"], original.shape)
                else:
                    expected = warm if action == "on" else original
                np.testing.assert_array_equal(output, expected)
                verified_outputs[role] = output
                hits[action] += 1
                hits["correct"] += int(action == role.rsplit("-", 1)[1])
            scores = measure(original, warm, verified_outputs, masks)
            if hits["correct"] != result["results"][name]["hits"] or scores != result["results"][name]["scores"]:
                raise ValueError("Output scores do not reproduce")
            group_counts[name] = hits
    json_to(report, {"verified_images": len(pngs), "verified_decisions": sum(sum(row[key] for key in ("on", "off", "fallback"))
                                                                              for row in group_counts.values()),
                     "group_counts": group_counts, "report_sha256": [digest(root / "results.json") for root in (first, second)],
                     "prediction_sha256": [row["prediction_sha256"] for row in results]})
    print(group_counts)


if __name__ == "__main__":
    parser = ArgumentParser(description=__doc__)
    for arg in ("base", "pack", "first", "second", "report"):
        parser.add_argument(arg, type=Path)
    run(**vars(parser.parse_args()))
