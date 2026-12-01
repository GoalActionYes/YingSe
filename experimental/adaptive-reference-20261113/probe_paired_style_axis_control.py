"""Substitute known parameters separately in the frozen target-based renderer."""

from argparse import ArgumentParser
from itertools import combinations
import json
from pathlib import Path
from shutil import copyfile
from time import monotonic

import numpy as np

from probe_paired_style_response import EXPORTS, REGIONS, WARMTH, examine, grade, put, read_photo
from probe_reference_relative_cast import json_from
from verify_clemons_frontal_warmth import BOUNDS, WEIGHTS, crop, project_color


PARENT = "70a2f6011bce32713bccdb45decbe9b5b470e42cd6aaafceda6e09a8c9f8f1c6"
PARENT_DIR = "paired-style-response-a"
ARMS = ("frozen", "warmth_known", "exposure_known", "both_known")
CONTROL = {"clemons": {"off": (0., 0.), "on": (WARMTH, 0.)},
           "gros": {"off": (0., 0.), "on": (.10, 0.), "dark": (0., -.14)}}


def controls(weights, truth):
    warmth, exposure = weights
    true_warmth, true_exposure = truth
    return dict(zip(ARMS, (weights, (true_warmth, exposure), (warmth, true_exposure), truth)))


def projection(actual, desired):
    magnitude = float(np.abs(desired).mean())
    response = float(np.vdot(actual, desired) / np.vdot(desired, desired)) if magnitude >= 1. else None
    error = float(np.abs(actual - desired).mean())
    return {"projection": response, "mae": error, "expected_mae": magnitude,
            "passed": response is not None and .75 <= response <= 1.25 and error <= 3.}


def endpoint(original, expected, image):
    delta = image.astype(np.int32) - expected.astype(np.int32)
    return dict(rgb=float(np.abs(delta).mean()), luma=float(np.abs(delta @ WEIGHTS).mean() / 10000),
                chroma=float(np.abs(project_color(delta)).mean()), actual_change=float(np.abs(image.astype(np.int32)-original).mean()))


def look_at(frames, expected, original, name, zone, bounds):
    def cut(image):
        return image if zone == "whole" else crop(image, name, zone, bounds)

    reading = {"cases": {}, "off_span": 0.}
    target = cut(original.astype(np.int32))
    expected = {role: cut(pixels.astype(np.int32)) for role, pixels in expected.items()}
    for label, frames_by_role in frames.items():
        areas = {role: cut(image.astype(np.int32)) for role, image in frames_by_role.items()}
        off = areas["off"]
        endpoints = {role: endpoint(target, expected[role], image) for role, image in areas.items()}
        warm = projection(project_color(areas["on"] - off), project_color(expected["on"] - target))
        dark = None
        if "dark" in areas:
            dark = projection((areas["dark"] - off) @ WEIGHTS / 10000, (expected["dark"] - target) @ WEIGHTS / 10000)
        valid = np.logical_and.reduce([np.all((f >= 16) & (f <= 239), axis=-1) for f in areas.values()])
        reading["cases"][label] = dict(warm=warm, dark=dark, ends=endpoints, coverage=float(valid.mean()))
    off = [cut(states["off"].astype(np.int32)) for states in frames.values()]
    reading["off_span"] = max(float(np.abs(project_color(b-a)).mean()) for a,b in combinations(off, 2))
    coverage = np.logical_and.reduce([np.all((cut(pic) >= 16) & (cut(pic) <= 239), axis=-1)
                                     for states in frames.values() for pic in states.values()])
    reading["common"] = float(coverage.mean())
    reading["max_endpoint"] = max(value["rgb"] for rows in reading["cases"].values() for value in rows["ends"].values())
    reading["max_luma"] = max(value["luma"] for rows in reading["cases"].values() for value in rows["ends"].values())
    reading["max_chroma"] = max(value["chroma"] for rows in reading["cases"].values() for value in rows["ends"].values())
    reading["passed"] = (reading["off_span"] <= 3. and reading["common"] >= .5 and reading["max_endpoint"] <= 3.
                         and all(row["warm"]["passed"] and (row["dark"] is None or row["dark"]["passed"])
                                 for row in reading["cases"].values()))
    return reading


def group_outputs(target, destination, root, study, name, group, bounds):
    rules = CONTROL["gros" if group == "gros" else "clemons"]
    expected = {role: grade(target, weights) for role, weights in rules.items()}
    zones = ("whole", "cheek") if group == "gros" else tuple(study["rendered"][name][group]["paired"]["scores"])
    by_arm = {arm: {} for arm in ARMS}
    exports = {arm: {} for arm in ARMS}
    truth_outputs = {}
    for case, source in study["inputs"][group].items():
        for arm in ARMS:
            by_arm[arm][case] = {}
        for role, known in rules.items():
            prediction = source[role]["native"]["paired"]
            if prediction is None:
                raise ValueError(f"Frozen predictions missing for {group}/{case}/{role}")
            for arm, weights in controls(prediction, known).items():
                slug = f"{case}-{role}"
                if arm == "frozen" and group != "gros":
                    identity = study["rendered"][name][group]["paired"]["hashes"][slug]
                    image = read_photo(root / name / group / f"{slug}.png", identity)
                    exports[arm][slug] = {"archive": identity, "weights": weights}
                else:
                    image = grade(target, weights) if arm != "both_known" else expected[role]
                    path = destination / arm / f"{slug}.png"
                    if arm == "both_known" and role in truth_outputs:
                        existing, sha = truth_outputs[role]
                        copyfile(existing, path)
                    else:
                        sha = put(path, image)
                        if arm == "both_known":
                            truth_outputs[role] = (path, sha)
                    exports[arm][slug] = {"output": sha, "weights": weights}
                by_arm[arm][case][role] = image
    scores = {}
    for arm, frames in by_arm.items():
        rows = {zone: look_at(frames, expected, target, name, zone, bounds) for zone in zones}
        if arm == "frozen" and group != "gros":
            for zone, row in rows.items():
                saved = study["rendered"][name][group]["paired"]["scores"][zone]
                for fresh, old in (("off_span", "capture_drift"), ("max_endpoint", "absolute_mae"), ("common", "common")):
                    np.testing.assert_allclose(row[fresh], saved[old], atol=1e-12)
                assert {key: value["warm"]["passed"] for key, value in row["cases"].items()} == {
                    key: value["passed"] for key, value in saved["warming"].items()}
        if arm == "both_known":
            for case, by_role in frames.items():
                for role, value in by_role.items():
                    np.testing.assert_array_equal(value, expected[role])
                np.testing.assert_array_equal(by_role["off"], target)
        if group != "gros":
            old_pairs = {case: (by_role["off"], by_role["on"]) for case, by_role in frames.items()}
            for zone, row in rows.items():
                old_score = examine(target, old_pairs, name, zone, bounds)
                assert row["passed"] == (old_score["passed"] and old_score["absolute_mae"] <= 3.)
        scores[arm] = {"passed": all(value["passed"] for value in rows.values()), "zones": rows}
    return dict(scores=scores, exports=exports)


def run(base, output):
    begin = monotonic()
    root = base / PARENT_DIR
    study = json_from(root / "results.json", PARENT)
    bounds = json_from(BOUNDS, REGIONS)
    receipt = json_from(base / "clemons-frontal-warmth-a/exports.json", EXPORTS)["13"]
    plan = (("gros", ("clemons09", "clemons10")), ("linus", ("clemons09", "clemons10", "gros")))
    output.mkdir()
    reports = {}
    for name, groups in plan:
        target = read_photo(base / "portrait-white-balance-choice-a/inputs" / f"{name}.png", receipt["targets"][name])
        reports[name] = {}
        for group in groups:
            reports[name][group] = group_outputs(target, output / name / group, root, study, name, group, bounds)
            if monotonic() - begin > 240:
                raise TimeoutError("Axis substitution exceeded CPU budget")
    with (output / "results.json").open("x", encoding="utf-8", newline="\n") as stream:
        json.dump(dict(parent=PARENT, data=reports), stream, indent=2, allow_nan=False)
        stream.write("\n")
    print({name: {group: [arm for arm, row in result["scores"].items() if row["passed"]]
                  for group, result in groups.items()} for name, groups in reports.items()}, flush=True)


if __name__ == "__main__":
    parser = ArgumentParser(description=__doc__)
    parser.add_argument("base", type=Path)
    parser.add_argument("output", type=Path)
    arguments = parser.parse_args()
    run(arguments.base, arguments.output)
