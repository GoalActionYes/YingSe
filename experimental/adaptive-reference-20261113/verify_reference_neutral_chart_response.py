"""Independently recompute chart measurements and folds from frozen PNGs."""

from argparse import ArgumentParser
from pathlib import Path

import numpy as np

from probe_reference_neutral_chart_response import CELL, FAMILIES, HEIGHT, LAYOUTS, LEVELS, LOOK, METRICS
from probe_target_mirror_chroma import checked_json, digest, json_to
from probe_warmth_development_workbench import read_export


def hashes(root):
    return {path.relative_to(root): digest(path) for path in root.rglob("*")
            if path.is_file() and path.relative_to(root).parts[0] != "session"}


def read_scores(artifacts, exports, results):
    chart_shape = (HEIGHT, len(LEVELS) * CELL, 3)
    rgb = np.arange(256) / 255.
    log_linear = np.empty(256)
    log_linear[0] = -np.inf
    for i in range(1, len(rgb)):
        log_linear[i] = np.log(rgb[i]/12.92) if rgb[i] <= .04045 else 2.4*np.log((rgb[i]+.055)/1.055)
    weights = np.asarray(results["controls"]["projection_weights"])
    np.testing.assert_allclose([weights.sum(), weights @ np.asarray(LEVELS)], 0, atol=1e-10)
    all_valid, routes = 0, {}
    for layout, families in results["measurement"].items():
        source = artifacts / f"{layout}.png"
        original = read_export(source, digest(source), chart_shape)
        name = f"identity-{digest(source)}.png"
        np.testing.assert_array_equal(read_export(artifacts / "13" / name, results["identity"][layout], chart_shape), original)
        for family, rows in families.items():
            case = f"{layout}-{family}"
            for role, recorded in rows.items():
                receipt = exports["outputs"][case][role]
                variant = receipt["analysis"]["method"]
                routes[variant] = routes.get(variant, 0) + 1
                picture = read_export(artifacts / "13/cases" / case / f"{role}.png", receipt["output"], chart_shape)
                patches = [part[48:144, 16:32] for part in np.hsplit(picture, len(LEVELS))]
                if layout == "descending":
                    patches = patches[::-1]
                values = []
                for part, bounds in zip(patches, recorded["range_rgb8"], strict=True):
                    low, high = part.min(), part.max()
                    assert [low, high] == bounds
                    value = (np.median(log_linear[part[..., 0]] - log_linear[part[..., 2]])
                             if low >= 16 and high <= 239 else None)
                    values.append(value)
                valid = None not in values
                for value, old in zip(values, recorded["level_log_red_blue"], strict=True):
                    if value is None:
                        assert old is None
                    else:
                        np.testing.assert_allclose(value, old, atol=1e-12, rtol=0)
                if valid:
                    all_valid += 1
                    expected = [sum(values)/6, (sum(values[3:])-sum(values[:3]))/3, weights@values]
                    np.testing.assert_allclose([recorded[key] for key in METRICS], expected, atol=1e-12, rtol=0)
                else:
                    assert all(recorded[key] is None for key in METRICS)
    return all_valid, routes


def rebuild_folds(results):
    score = results["measurement"]
    counts = {}
    for key, trained in results["folds"].items():
        counts[key] = {}
        for family, fold in trained.items():
            training = [case for src, case in score["ascending"].items() if src != family]
            ranges = [[row[key] for case in training for role, row in case.items() if role.endswith("-" + state)]
                      for state in ("off", LOOK)]
            options = (1,) if key == "shape" else (1, -1)
            expected = None
            if all(None not in group for group in ranges):
                for direction in options:
                    top = max(direction * x for x in ranges[0])
                    bottom = min(direction * x for x in ranges[1])
                    if top < bottom:
                        expected = dict(boundary=(top+bottom)/2, training_gap=bottom-top, direction=direction)
            assert expected == fold["threshold"]
            correct = 0
            for layout in LAYOUTS:
                for role, row in score[layout][family].items():
                    value = row[key]
                    prediction = (expected["direction"] * value > expected["boundary"]
                                  if expected is not None and value is not None else None)
                    assert prediction == fold["predictions"][layout][role]
                    if role.endswith(("-off", "-" + LOOK)) and prediction is not None:
                        correct += prediction == role.endswith("-" + LOOK)
            assert correct == fold["correct"]
            counts[key][family] = correct
    return counts


def verify(first, second, receipt):
    identity = hashes(first)
    if identity != hashes(second):
        raise ValueError("The frozen render and numerical receipt did not reproduce")
    results = checked_json(first / "results.json", identity[Path("results.json")])
    exports = checked_json(first / "exports.json", results["export_receipt"])
    valid, routes = read_scores(first, exports, results)
    counts = rebuild_folds(results)
    totals = {metric: sum(arms.values()) for metric, arms in counts.items()}
    assert results["passed"] == (totals["shape"] == 24 and totals["mean"] < 24 and totals["tone_difference"] < 24)
    json_to(receipt, dict(report=identity[Path("results.json")], export_receipt=results["export_receipt"],
                          script=results["script"], protocol=results["protocol"], checkpoint=results["checkpoint"],
                          verifier=digest(Path(__file__)), matching_files=len(identity),
                          measured_exports=valid, routes=routes, correct=counts, controls=results["controls"],
                          held_out_shape=results["folds"]["shape"], passed=results["passed"]))
    print(f"Verified {len(identity)} reproducible artifacts, {valid} measured PNGs and all fold decisions.")


if __name__ == "__main__":
    parser = ArgumentParser(description=__doc__)
    for name in ("first", "second", "receipt"):
        parser.add_argument(name, type=Path)
    args = parser.parse_args()
    verify(args.first, args.second, args.receipt)
