"""Verify the image hashes and recompute classification and color gates."""

from argparse import ArgumentParser
import json
from pathlib import Path

import numpy as np

from verify_sony_profile_capture_cross import measure
from verify_target_lamp_crossed_look import digest, load, read_png


GROUPS = ("clemons", "gros", "mit")
VIEWS = ("native", "jpeg92_420")
ARMS = ("color", "noise")


def refit(records, held_out, channel):
    groups = [key for key in GROUPS if key != held_out]
    inputs = []
    for group in groups:
        clean, grade = [], []
        for row in records[group].values():
            value = row["views"]["native"][channel]
            if value is not None:
                (grade if row["edited"] else clean).append(value)
        if not clean or not grade:
            return None
        inputs.append((np.array(clean), np.array(grade)))
    points = [np.vstack(items) for items in inputs]
    mean = sum(set_.mean(axis=0) for set_ in points) / len(points)
    scale = np.maximum(np.sqrt(sum(((rows-mean)**2).mean(axis=0) for rows in points) / len(points)), .001)
    a, b = sum(clean.mean(axis=0) for clean, _ in inputs), sum(grade.mean(axis=0) for _, grade in inputs)
    return a / len(inputs), b / len(inputs), scale


def expected_prediction(features, fit):
    if features is None or fit is None:
        return None
    off, on, scale = fit
    distance_difference = (((features-off)/scale)**2 - ((features-on)/scale)**2).sum()
    return None if abs(distance_difference) <= 1e-12 else bool(distance_difference > 0)


def verify_labels(folder, results):
    observations = results["observations"]
    count = 0
    for group, photographs in observations.items():
        fitted = {arm: refit(observations, group, arm) for arm in ARMS}
        for codec in VIEWS:
            for name, row in photographs.items():
                props = row["views"][codec]
                read_png(folder / "reference" / group / f"{name}-{codec}.png", props["sha256"])
            for arm in ARMS:
                table = [[0, 0, 0], [0, 0, 0]]
                for name, row in photographs.items():
                    choice = expected_prediction(row["views"][codec][arm], fitted[arm])
                    archived = results["predictions"][group][codec][arm][name]
                    if choice is not archived:
                        raise ValueError(f"Different prediction: {group}/{codec}/{arm}/{name}")
                    table[int(row["edited"])][2 if choice is None else int(choice)] += 1
                    count += 1
                if table != results["matrices"][group][codec][arm]:
                    raise ValueError("Incorrect classification summary")
    return count


def verify_renders(base, folder, result):
    archive = base / "target-lamp-crossed-look-a"
    images = load(archive / "inputs.json")
    exports = load(archive / "exports.json")
    replays = load(archive / "replays.json")
    saved = load(archive / "results.json")
    read_png(folder / "comparison.png", result["panel_sha256"])
    count = 0
    for group, row in result["renders"].items():
        key = f"{group}/target-base"
        read = images[group]
        directory = archive / "input" / group
        source_png = read["target"]["target-base"]["png"]
        original = read_png(directory / "target-base.png", source_png).astype(float)
        expected = read_png(archive / "offline" / key / "expected.png",
                            saved["cases"][key]["expected"]).astype(float)
        masks = {name: read_png(directory / f"region-{name}.png", sha) == 255
                 for name, sha in read["regions"].items()}
        for arm, comparisons in row["scores"].items():
            for lamp, compared in comparisons.items():
                frames = {}
                for state in ("off", "on"):
                    alias = f"{lamp}-{state}"
                    if arm == "13":
                        path = archive / "normal" / "cases" / key / f"{alias}.png"
                        sha = exports["outputs"][key][alias]["output"]
                    elif arm == "half":
                        path = archive / "offline" / key / f"half-{alias}.png"
                        sha = replays[key][alias]["half"]
                    else:
                        path = folder / "candidate" / group / f"{alias}.png"
                        sha = row["candidate_hashes"][alias]
                    frame = read_png(path, sha).astype(float)
                    if arm == "probe":
                        pick = result["predictions"][group]["native"]["noise"][alias]
                        np.testing.assert_array_equal(frame, expected if pick else original)
                    frames[state] = frame
                tests = []
                for state, zones in compared["scores"].items():
                    actual = frames["off"] if state == "off" else frames["on"]
                    truth = original if state == "off" else expected
                    start = frames["off"] if state == "response" else original
                    for name, values in zones.items():
                        tests.append(measure(values, actual, truth, original, start, masks[name], f"{key}/{arm}/{lamp}/{state}/{name}"))
                        count += 1
                if all(tests) != compared["pass"]:
                    raise ValueError(f"Gate mismatch: {key}/{arm}/{lamp}")
    return count


def audit(base, first, second):
    paths = {p.relative_to(first) for p in first.rglob("*.png")}
    other = {p.relative_to(second) for p in second.rglob("*.png")}
    if paths != other or any(digest(first/p) != digest(second/p) for p in paths):
        raise ValueError("Different output under reversed source order")
    result = load(first / "results.json")
    if result != load(second / "results.json"):
        raise ValueError("Different metrics under reversed source order")
    labels = verify_labels(first, result) + verify_labels(second, result)
    zones = verify_renders(base, first, result) + verify_renders(base, second, result)
    print(f"{len(paths)} identical PNGs, {labels} classification and {zones} region checks across both runs")
    return result, {"pngs": len(paths), "labels": labels, "regions": zones}


def write_evidence(path, result, checked):
    values = {key: result[key] for key in ("protocol_sha256", "look", "model", "matrices", "predictions", "panel_sha256")}
    values["verification"] = checked
    values["observations"] = {group: {name: {"source": row["source"], "tiles": {
        codec: data["tiles"] for codec, data in row["views"].items()}} for name, row in records.items()}
        for group, records in result["observations"].items()}
    values["renders"] = {group: {
        arm: {lamp: {"pass": row["pass"], "readouts": {phase: {zone: [
            round(m["mae"], 6), round(m["projection"], 6) if m["projection"] is not None else None]
            for zone, m in areas.items()} for phase, areas in row["scores"].items()}}
            for lamp, row in lamps.items()}
        for arm, lamps in current["scores"].items()} for group, current in result["renders"].items()}
    values["readout_fields"] = ["mae_rgb8", "projection"]
    with path.open("x", encoding="utf-8", newline="\n") as file:
        json.dump(values, file, separators=(",", ":"), sort_keys=True)
        file.write("\n")


if __name__ == "__main__":
    cli = ArgumentParser(description=__doc__)
    for field in ("base", "first", "second"):
        cli.add_argument(field, type=Path)
    cli.add_argument("--evidence", type=Path)
    args = cli.parse_args()
    result, checked = audit(args.base, args.first, args.second)
    if args.evidence:
        write_evidence(args.evidence, result, checked)
