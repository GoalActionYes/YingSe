"""Verify two independent training orders and recompute the saved PNG ratings."""

from argparse import ArgumentParser
import json
from pathlib import Path

import numpy as np

from probe_pixls_creator_gold200 import REGIONS
from probe_rawmakase_warm_portraits import areas_for
from verify_sony_profile_capture_cross import artifact_paths, measure
from verify_target_lamp_crossed_look import digest, load, read_png


def verify_weights(folder, result):
    for family, group in result["training"].items():
        sample_counts = {record["samples"] for record in group.values()}
        if len(sample_counts) != 1:
            raise ValueError(f"Different training budgets: {family}")
        for method, record in group.items():
            if (record["updates"] != 160 or any(scene.split("-")[0] == family for scene in record["training_groups"])
                    or digest(folder / f"{family}-{method}.pt") != record["weight_sha256"]):
                raise ValueError(f"Lost training partition or weight integrity: {family}/{method}")


def verify_images(folder, data, base):
    exports = load(folder / "exports.json")
    warm = base / "warm-codec-training-input"
    original_ids = load(warm / "inputs.json")
    room = base / "target-lamp-crossed-look-a" / "input/mit/target-base.png"
    count = 0
    for family, row in data["controlled"].items():
        group = folder / family
        target = warm / original_ids["target_file"] if family in ("ambient", "mit") else room
        original = read_png(target, row["target"]).astype(np.float64)
        masks = {name: read_png(group / f"mask-{name}.png", sha) == 255 for name, sha in row["masks"].items()}
        truths = {state: read_png(group / f"expected-{state}.png", sha).astype(np.float64)
                  for state, sha in row["expected"].items()}
        images = {}
        for version in ("stable", "13"):
            same = folder / version / f"identity-{row['target']}.png"
            receipt = exports[version]
            np.testing.assert_array_equal(read_png(same, receipt["identities"][row["target"]]), original)
            images[version] = {role: read_png(folder / version / "cases" / family / f"{role}.png",
                                             value["output"]).astype(np.float64)
                               for role, value in receipt["outputs"][family].items()}
        start = original.astype(np.float32) / 255 * .5
        images["half"] = {role: np.rint((start + image.astype(np.float32) / 255 * .5) * 255).astype(np.float64)
                          for role, image in images["13"].items()}
        for method, predictions in row["predictions"].items():
            images[method] = {role: read_png(group / method / f"{role}.png", value["sha256"]).astype(np.float64)
                              for role, value in predictions.items()}
            for item in predictions.values():
                if not all(-1 <= value <= 1 for value in item["value"]):
                    raise ValueError("Out-of-range operator")
        for method, scored in row["scores"].items():
            for role, entry in scored.items():
                lamp, state = role.split("-")
                checks = []
                for kind, zones in entry["metrics"].items():
                    start = images[method][f"{lamp}-off"] if kind == "response" else original
                    for zone, recorded in zones.items():
                        checks.append(measure(recorded, images[method][role], truths[state], original,
                                              start, masks[zone], f"{family}/{role}/{method}/{zone}"))
                        count += 1
                if all(checks) != entry["passed"]:
                    raise ValueError("Inconsistent gate")
    return count


def verify_authors(base, folder, data):
    read_png(folder / "author/compare.png", data["author_board"])
    source = base / "pixls-creator-gold200-prepared-a"
    photos = load(source / "sources.json")["photos"]
    boxes = load(REGIONS)
    count = 0
    for case, arms in data["authors"].items():
        original = read_png(source / "a" / f"{case}-off.png", photos[case]["pngs"]["a"]["off"])
        masks = areas_for(original, boxes[case])
        original = original.astype(np.float64)
        expected = read_png(folder / "author" / f"{case}-expected.png").astype(np.float64)
        native = read_png(source / "a" / f"{case}-on.png", photos[case]["pngs"]["a"]["on"]).astype(np.float64)
        np.testing.assert_array_equal(expected, np.rint(original + .8 * (native-original)))
        for method, result in arms.items():
            frames = {state: read_png(folder / "author" / f"{case}-{method}-{state}.png", sha).astype(np.float64)
                      for state, sha in result["pngs"].items()}
            flags = []
            for state, scores in result["scores"].items():
                truth = original if state == "off" else expected
                replacement = frames["off"] if state == "response" else original
                actual = frames["off"] if state == "off" else frames["on"]
                for name, value in scores.items():
                    flags.append(measure(value, actual, truth, original, replacement, masks[name],
                                         f"{case}/{method}/{state}/{name}"))
                    count += 1
            if all(flags) != result["passed"]:
                raise ValueError("Independent author grade gate differs")
    return count


def audit(base, first, second):
    paths = artifact_paths(first)
    if paths != artifact_paths(second) or any(digest(first/p) != digest(second/p) for p in paths):
        raise ValueError("PNG renders changed between training orders")
    data = load(first / "results.json")
    if data != load(second / "results.json"):
        raise ValueError("Evidence changed between training orders")
    verification = {"png_count": len(paths), "checked_weights": 16, "region_count": 0}
    for folder in (first, second):
        verify_weights(folder, data)
        verification["region_count"] += verify_images(folder, data, base)
        verification["region_count"] += verify_authors(base, folder, data)
    print(verification)
    return data, verification


def save_evidence(path, data, verified):
    result = {key: value for key, value in data.items() if key not in ("controlled", "authors")}
    result["scores"] = {}
    for family, row in data["controlled"].items():
        result["scores"][family] = {
            arm: {role: {kind: {area: [round(cell["mae"], 6), cell["projection"]]
                                  for area, cell in zones.items()} for kind, zones in value["metrics"].items()}
                  for role, value in reports.items()} for arm, reports in row["scores"].items()}
    result["gates"] = {family: {arm: {role: row["passed"] for role, row in scores.items()}
                               for arm, scores in data["controlled"][family]["scores"].items()}
                       for family in data["controlled"]}
    result["parameters"] = {family: row["predictions"] for family, row in data["controlled"].items()}
    result["authors"] = data["authors"]
    result["verified"] = verified
    result["score_fields"] = ["mae_rgb8", "projection"]
    with path.open("x", encoding="utf-8", newline="\n") as handle:
        json.dump(result, handle, separators=(",", ":"), sort_keys=True)
        handle.write("\n")


if __name__ == "__main__":
    cli = ArgumentParser(description=__doc__)
    for field in ("base", "first", "second"):
        cli.add_argument(field, type=Path)
    cli.add_argument("--evidence", type=Path)
    args = cli.parse_args()
    data, verified = audit(args.base, args.first, args.second)
    if args.evidence:
        save_evidence(args.evidence, data, verified)
