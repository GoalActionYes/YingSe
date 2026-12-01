"""Check factorial inputs, RGB8 rendering and region gates from the archived PNGs."""

from argparse import ArgumentParser
from itertools import combinations
import json
from pathlib import Path

import numpy as np

from probe_paired_style_axis_control import ARMS, CONTROL, EXPORTS, PARENT, PARENT_DIR, REGIONS
from probe_reference_relative_cast import json_from
from verify_clemons_frontal_warmth import BOUNDS, WEIGHTS, crop, fingerprint, linear_rgb, rgb
from verify_paired_style_response import independent_grade


def color_codes(delta):
    return 10000 * delta[..., (0, 2)] - (delta @ WEIGHTS)[..., None]


def check_response(got, actual, wanted):
    diff = float(np.abs(actual - wanted).mean() / 10000)
    power = float(np.vdot(wanted.astype(float), wanted.astype(float)))
    magnitude = float(np.abs(wanted).mean() / 10000)
    np.testing.assert_allclose(diff, got["mae"], atol=1e-10)
    np.testing.assert_allclose(magnitude, got["expected_mae"], atol=1e-10)
    value = float(np.vdot(actual.astype(float), wanted.astype(float)) / power) if magnitude >= 1. else None
    passed = value is not None and .75 <= value <= 1.25 and diff <= 3.
    if value is None:
        assert got["projection"] is None
    else:
        np.testing.assert_allclose(value, got["projection"], atol=1e-9)
    assert passed == got["passed"]


def verify_scores(raw, scores, expected, original, name, zone, bounds):
    def cut(image):
        return image if zone == "whole" else crop(image, name, zone, bounds)

    target = cut(original)
    desired = {role: cut(frame) for role, frame in expected.items()}
    frames = {slug: cut(value) for slug, value in raw.items()}
    roles = tuple(desired)
    supported = []
    dark_signal = None if "dark" not in roles else (desired["dark"] - target) @ WEIGHTS
    warm_signal = color_codes(desired["on"] - target)
    old = []
    for tag, row in scores["cases"].items():
        selected = {role: frames[f"{tag}-{role}"] for role in roles}
        off = selected["off"]
        old.append(off)
        for role in roles:
            delta = selected[role] - desired[role]
            np.testing.assert_allclose(np.abs(delta).mean(), row["ends"][role]["rgb"], atol=1e-9)
            np.testing.assert_allclose(np.abs(delta @ WEIGHTS).mean()/10000, row["ends"][role]["luma"], atol=1e-9)
            np.testing.assert_allclose(np.abs(color_codes(delta)).mean()/10000, row["ends"][role]["chroma"], atol=1e-9)
        check_response(row["warm"], color_codes(selected["on"] - off), warm_signal)
        if dark_signal is not None:
            check_response(row["dark"], (selected["dark"] - off) @ WEIGHTS, dark_signal)
        common = np.logical_and.reduce([np.all((image >= 16) & (image <= 239), axis=-1) for image in selected.values()])
        np.testing.assert_allclose(common.mean(), row["coverage"], atol=1e-12)
        supported.append(common)
    coverage = np.logical_and.reduce(supported).mean()
    np.testing.assert_allclose(coverage, scores["common"], atol=1e-12)
    span = max(np.abs(color_codes(a-b)).mean()/10000 for a,b in combinations(old, 2))
    np.testing.assert_allclose(span, scores["off_span"], atol=1e-9)
    joint = bool(coverage >= .5 and span <= 3 and all(case["warm"]["passed"] and (case["dark"] is None or case["dark"]["passed"])
                 and all(ends["rgb"] <= 3 for ends in case["ends"].values()) for case in scores["cases"].values()))
    assert joint == scores["passed"]


def blue_clipping_diagnostic(first, original, group):
    blue = linear_rgb(original[..., 2])
    expected = independent_grade(original, CONTROL["gros"]["on"])
    desired = color_codes(expected - original).astype(float)
    results = {}
    for key in ("gros2-cold", "gros4-cold"):
        frames = []
        clipped = np.zeros(blue.shape, dtype=bool)
        for stage in ("off", "on"):
            tag = f"{key}-{stage}"
            trace = group["exports"]["exposure_known"][tag]
            warmth, exposure = trace["weights"]
            assert exposure == 0.
            clipped |= blue * np.exp(-warmth) > 1.
            frames.append(rgb(first / "linus/gros/exposure_known" / f"{tag}.png", trace["output"]))
        actual = color_codes(frames[1] - frames[0]).astype(float)
        projections = []
        for mask in (clipped, ~clipped):
            response, signal = actual[mask], desired[mask]
            projections.append(float(np.vdot(response, signal) / np.vdot(signal, signal)))
        results[key] = dict(clipped=float(clipped.mean()), energy=float(np.square(desired[clipped]).sum() / np.square(desired).sum()),
                            projection_clipped=projections[0], projection_remaining=projections[1])
    return results


def verify(base, first, second):
    matches = fingerprint(first)
    assert matches == fingerprint(second)
    root = base / PARENT_DIR
    study = json_from(root / "results.json", PARENT)
    report = json.loads((first / "results.json").read_bytes())
    assert report["parent"] == PARENT
    bounds = json_from(BOUNDS, REGIONS)
    targets = json_from(base / "clemons-frontal-warmth-a/exports.json", EXPORTS)["13"]["targets"]
    checked = archived = 0
    for name, groups in report["data"].items():
        original = rgb(base / "portrait-white-balance-choice-a/inputs" / f"{name}.png", targets[name])
        for group, row in groups.items():
            rules = CONTROL["gros" if group == "gros" else "clemons"]
            desired = {role: independent_grade(original, settings) for role, settings in rules.items()}
            for arm in ARMS:
                frames = {}
                for slug, saved in row["exports"][arm].items():
                    key, role = slug.rsplit("-", 1)
                    w, e = study["inputs"][group][key][role]["native"]["paired"]
                    known_w, known_e = rules[role]
                    parameters = (known_w if arm in ("warmth_known", "both_known") else w,
                                  known_e if arm in ("exposure_known", "both_known") else e)
                    assert tuple(saved["weights"]) == parameters
                    if "archive" in saved:
                        path = root / name / group / f"{slug}.png"
                        frame = rgb(path, saved["archive"])
                        archived += 1
                    else:
                        path = first / name / group / arm / f"{slug}.png"
                        frame = rgb(path, saved["output"])
                        checked += 1
                    np.testing.assert_array_equal(frame, desired[role] if arm == "both_known" else independent_grade(original, parameters))
                    frames[slug] = frame
                scores = row["scores"][arm]
                for zone, expected in scores["zones"].items():
                    verify_scores(frames, expected, desired, original, name, zone, bounds)
                assert scores["passed"] == all(zone["passed"] for zone in scores["zones"].values())
    assert checked == 192 and archived == 40 and len(matches) == 193
    print(f"{len(matches)} identical artifacts; {checked} new and {archived} frozen full-size results checked.")
    print(matches["results.json"])
    linus = rgb(base / "portrait-white-balance-choice-a/inputs/linus.png", targets["linus"])
    print(json.dumps(blue_clipping_diagnostic(first, linus, report["data"]["linus"]["gros"])))


if __name__ == "__main__":
    parser = ArgumentParser(description=__doc__)
    for name in ("base", "first", "second"):
        parser.add_argument(name, type=Path)
    arguments = parser.parse_args()
    verify(arguments.base, arguments.first, arguments.second)
