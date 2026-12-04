"""Recompute the fixed gates from exported PNGs, without calling the scorer."""

from argparse import ArgumentParser
import json
from pathlib import Path

import numpy as np

from verify_target_lamp_crossed_look import assert_close, digest, load, read_png


def artifact_paths(folder):
    paths = (p.relative_to(folder) for p in folder.rglob("*.png"))
    return {path for path in paths if not {"session", "jobs"}.intersection(path.parts)}


def compare_renders(first, second):
    paths = artifact_paths(first)
    if paths != artifact_paths(second) or any(digest(first / p) != digest(second / p) for p in paths):
        raise ValueError("The two render orders did not produce the same PNGs")
    for version in ("stable", "13"):
        # The normal workstation names job folders with a fresh ID on each run.
        hashes = [sorted(digest(p) for p in (folder / version / "jobs").rglob("*.png"))
                  for folder in (first, second)]
        if hashes[0] != hashes[1]:
            raise ValueError(f"The workstation job PNGs differ for {version}")
    if load(first / "results.json") != load(second / "results.json"):
        raise ValueError("The two render orders did not produce the same metrics")
    return len(paths)


def measure(record, actual, expected, original, before, mask, label):
    response = actual[mask] - before[mask]
    signal = expected[mask] - original[mask]
    mean_delta = np.mean(np.abs(signal))
    projection = np.vdot(response, signal) / np.vdot(signal, signal) if mean_delta >= 1 else None
    error = np.mean(np.abs(response - signal))
    for key, observed in (("mae", error), ("expected_change", mean_delta), ("projection", projection),
                          ("pixels", int(mask.sum()))):
        assert_close(record[key], observed, f"{label}/{key}")
    return error <= 3 and (projection is None or .75 <= projection <= 1.25)


def verify(folder):
    result = load(folder / "results.json")
    exports = load(folder / "exports.json")
    for family, sha in result["panels"].items():
        read_png(folder / f"{family}.png", sha)
    count = 0
    for key, row in result["cases"].items():
        family, lamp = key.split("/")
        source = folder / "input" / family
        capture = result["inputs"][family]["captures"][lamp]["variants"]
        masks = {area: read_png(source / f"region-{area}.png", sha) == 255
                 for area, sha in result["inputs"][family]["regions"].items()}
        images = {name: {state: read_png(source / f"{lamp}-{name}-{state}.png", sha).astype(np.float64)
                         for state, sha in paths.items()} for name, paths in capture.items()}
        original = images[row["profile"]]["off"]
        correct = images[row["profile"]]
        wrong, = (values for profile, values in images.items() if profile != row["profile"])
        scored = folder / "scored" / key
        expected = read_png(scored / "expected.png", row["assets"]["expected"]).astype(np.float64)
        crossed = read_png(scored / "crossed.png", row["assets"]["crossed"]).astype(np.float64)
        for rendered, images in ((expected, correct), (crossed, wrong)):
            direct = np.rint(original + result["strength"] * (images["on"] - images["off"])).clip(0, 255)
            np.testing.assert_array_equal(rendered, direct)
        for area, mask in masks.items():
            measure(row["crossed"][area], crossed, expected, original, original, mask, f"{key}/{area}")
            count += 1
        for arm, lights in row["arms"].items():
            if arm != "half":
                info = exports[arm]
                target_sha = capture[row["profile"]]["off"]
                same = read_png(folder / arm / f"identity-{target_sha}.png", info["identities"][target_sha])
                np.testing.assert_array_equal(same, original)
                paths = info["outputs"][key]
            for light, phases in lights.items():
                frames = {}
                for phase in ("off", "on"):
                    role = f"{light}-{phase}"
                    if arm == "half":
                        path, sha = scored / f"half-{role}.png", row["half"][role]
                    else:
                        path, sha = folder / arm / "cases" / key / f"{role}.png", paths[role]["output"]
                    frames[phase] = read_png(path, sha).astype(np.float64)
                passed = []
                for phase in phases:
                    actual = frames["off"] if phase == "off" else frames["on"]
                    truth = original if phase == "off" else expected
                    before = frames["off"] if phase == "response" else original
                    for area, mask in masks.items():
                        passed.append(measure(phases[phase][area], actual, truth, original, before, mask,
                                              f"{key}/{arm}/{light}/{phase}/{area}"))
                        count += 1
                if all(passed) != row["pass"][arm][light]:
                    raise ValueError(f"Stored gate differs for {key}/{arm}/{light}")
    return count


def save_evidence(path, first, image_count, zone_count):
    result = load(first / "results.json")
    summary = {name: value for name, value in result.items() if name != "cases"}
    summary["full_results_sha256"] = digest(first / "results.json")
    summary["repeat"] = {"identical_pngs": image_count, "zone_checks": zone_count}
    summary["score_fields"] = ["mae", "expected_change", "projection", "new_endpoints"]

    def short_scores(scores):
        return {area: [round(score[key], 6) if score[key] is not None else None
                       for key in summary["score_fields"]] for area, score in scores.items()}

    summary["cases"] = {
        case: {"profile": row["profile"], "gate": row["pass"], "crossed": short_scores(row["crossed"]),
               "normal": {arm: {light: {phase: short_scores(value) for phase, value in phases.items()}
                                for light, phases in lights.items()} for arm, lights in row["arms"].items()}}
        for case, row in result["cases"].items()
    }
    with path.open("x", encoding="utf-8", newline="\n") as handle:
        json.dump(summary, handle, sort_keys=True, separators=(",", ":"))
        handle.write("\n")


if __name__ == "__main__":
    arguments = ArgumentParser(description=__doc__)
    arguments.add_argument("first", type=Path)
    arguments.add_argument("second", type=Path)
    arguments.add_argument("--evidence", type=Path)
    args = arguments.parse_args()
    images = compare_renders(args.first, args.second)
    checks = verify(args.first) + verify(args.second)
    print(f"{images} identical PNGs")
    print(f"{checks} independent zone checks across two runs")
    if args.evidence:
        save_evidence(args.evidence, args.first, images, checks)
