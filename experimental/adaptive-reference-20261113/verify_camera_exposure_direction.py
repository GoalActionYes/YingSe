"""Verify exposure projection and actual output scores independently from disk."""
from argparse import ArgumentParser
from hashlib import sha256
import json
from pathlib import Path

import numpy as np

from probe_paired_style_axis_control import CONTROL, PARENT
from probe_paired_style_response import EXPORTS, LABELS, REGIONS, fit, training_set, transform
from probe_camera_exposure_direction import camera_pairs, vector
from probe_reference_relative_cast import json_from
from verify_clemons_frontal_warmth import BOUNDS, WEIGHTS, crop, fingerprint, rgb
from verify_paired_style_axis_control import verify_scores
from verify_paired_style_response import independent_grade


def read_image(archive, base, first):
    return rgb((base if archive["archived"] else first)/archive["path"], archive["sha"])


def verify_direction(trace):
    gram = np.zeros((20,20))
    for source in trace["pairs"].values():
        for row in source.values():
            shift = np.subtract(row["dim"], row["normal"])
            np.testing.assert_allclose(np.linalg.norm(shift), row["norm"])
            shift /= row["norm"]
            gram += np.outer(shift, shift)/len(source)
    value, component = np.linalg.eigh(gram)
    dominant, chosen = component[:,-1], np.array(trace["direction"])
    np.testing.assert_allclose(np.outer(dominant, dominant), np.outer(chosen, chosen), atol=1e-10)
    np.testing.assert_allclose(value[-1]/value.sum(), trace["spectral_fraction"])
    return dominant


def verify_model(report, base):
    captured = camera_pairs(base)
    training, _ = training_set(base)
    center, spread, both = fit(training)
    for archive, series in captured.items():
        evidence = report["calibration"]["pairs"][archive]
        assert set(evidence) == set(series)
        for key, photos in series.items():
            for photo, item in zip(photos, ("normal", "dim"), strict=True):
                expected = vector(photo, center, spread)
                np.testing.assert_allclose(expected, evidence[key][item], atol=1e-10)
    computed = verify_direction(report["calibration"])
    original, adjusted, control = [np.array(report["model"][mode]) for mode in ("legacy", "camera", "shrink")]
    np.testing.assert_allclose(original, both["paired"], atol=1e-10)
    for trial in (adjusted,control):
        np.testing.assert_array_equal(trial[:,0], original[:,0])
    predicted = original[:,1] - (computed@original[:,1])*computed
    np.testing.assert_allclose(adjusted[:,1], predicted, atol=1e-10)
    control_ratio = np.linalg.norm(predicted)/np.linalg.norm(original[:,1])
    np.testing.assert_allclose(control[:,1], original[:,1]*control_ratio, atol=1e-10)
    assert set(report["folds"]) == {"dast","phone"}
    for held, row in report["folds"].items():
        assert set(row["trace"]["pairs"]) == ({"dast","phone"}-{held})
        direction = verify_direction(row["trace"])
        projected = original.copy()
        projected[:,1] = original[:,1] - np.dot(direction, original[:,1])*direction
        shrunk = original.copy()
        shrunk[:,1] *= np.linalg.norm(projected[:,1])/np.linalg.norm(original[:,1])
        by_mode = {"legacy": original, "camera": projected, "shrink": shrunk}
        limit = LABELS.max(axis=0)
        for code, outcomes in row["observations"].items():
            assert set(outcomes) == set(captured[held])
            for key, (anchor, under) in captured[held].items():
                inputs = {"normal":anchor,"camera_dim":under,
                          "digital_dark":transform(anchor,(0.,-.14)), "digital_bright":transform(anchor,(0.,.14))}
                for state, image in inputs.items():
                    normalized = vector(image, center, spread, code)
                    for scheme, coefficient in by_mode.items():
                        measured = outcomes[key][state][scheme]
                        if normalized is None:
                            assert measured is None
                        else:
                            result = np.clip(normalized@coefficient, -limit, limit)
                            np.testing.assert_allclose(result, measured, atol=1e-9)
            for scheme, tested in row["gates"].items():
                pairs = [x for x in tested[code]["paired"].values() if x is not None]
                good = sum(x["current"] < x["old"] for x in pairs)
                edited = sum(all(.75 <= amount <= 1.25 for amount in x["edit_projections"]) for x in pairs)
                result = tested[code]
                assert good == result["better"] and edited == result["edits"]
                assert len(pairs) <= len(outcomes)
                for key, observation in outcomes.items():
                    a, b, d, e = [observation[role][scheme] for role in
                                  ("normal", "camera_dim", "digital_dark", "digital_bright")]
                    known = result["paired"][key]
                    if known is None:
                        assert any(p is None for p in (a,b,d,e))
                    else:
                        actual = abs(a[1]-b[1])
                        legacy = [observation[state]["legacy"][1] for state in ("normal", "camera_dim")]
                        np.testing.assert_allclose(known["old"], abs(legacy[0]-legacy[1]))
                        np.testing.assert_allclose(known["current"], actual)
                        np.testing.assert_allclose(known["edit_projections"], [(a[1]-d[1])/.14,(e[1]-a[1])/.14])
                if pairs:
                    for key, column in (("median", "current"), ("old_median", "old")):
                        np.testing.assert_allclose(result[key], np.median([item[column] for item in pairs]))
                passed = len(pairs) == len(outcomes) and bool(pairs) and result["old_median"] > 0.
                passed = (passed and 4*good >= 3*len(outcomes) and 4*edited >= 3*len(outcomes)
                          and result["median"] <= .75*result["old_median"])
                assert result["passed"] == passed


def verify_author(frames, measured, name, label, bounds):
    off, on = frames["off"], frames["on"]
    needed = 1 if label == "warmth" else -1
    for zone, part in measured["zones"].items():
        a, b = [crop(frame, name, zone, bounds) for frame in (off,on)]
        support = np.min(np.stack((a,b)), axis=(0,3)) >= 16
        support &= np.max(np.stack((a,b)), axis=(0,3)) <= 239
        dv = (b-a)[support]
        np.testing.assert_allclose(part["coverage"], support.mean())
        if len(dv):
            response = (dv[:,0]-dv[:,2]) if label=="warmth" else dv@WEIGHTS/10000
            np.testing.assert_allclose(part["delta"], np.median(response))
        else:
            assert part["delta"] is None
    assert measured["passed"] == all(row["delta"] is not None and needed*row["delta"] >= 1.
                                     and row["coverage"] >= .5 for row in measured["zones"].values())


def verified_gates(summary):
    all_arms = ("legacy", "camera", "shrink")
    groups = summary["groups"]
    totals = {arm: sum(values[arm]["passed"] for values in groups.values()) for arm in all_arms}
    assert totals == summary["verdict"]["passes"]
    missing = set()
    for key, readings in groups.items():
        old, new = (readings[arm]["zones"] for arm in ("legacy", "camera"))
        for label, row in old.items():
            test = new[label]
            if row["common"] >= .5 > test["common"]:
                missing.add((key, label, "coverage"))
            if row["off_span"] <= 3. < test["off_span"]:
                missing.add((key, label, "capture"))
            for case, metric in row["cases"].items():
                changed = test["cases"][case]
                for tag in ("warm","dark"):
                    if metric[tag] is not None and metric[tag]["passed"] and not changed[tag]["passed"]:
                        missing.add((key, label, case, tag))
                for tag, end in metric["ends"].items():
                    if end["rgb"] <= 3. < changed["ends"][tag]["rgb"]:
                        missing.add((key, label, case, tag, "endpoint"))
    assert missing == {tuple(row) for row in summary["verdict"]["losses"]}
    confirmation = {key:all(item["passed"] for item in fold["gates"]["camera"].values())
                    for key, fold in summary["folds"].items()}
    author = all(item["camera"]["passed"] for item in summary["authors"].values())
    assert summary["verdict"]["camera_holdouts"] == confirmation and summary["verdict"]["artist"] == author
    assert summary["verdict"]["passed"] == (totals["camera"] > max(totals["legacy"],totals["shrink"])
                                           and not missing and all(confirmation.values()) and author)


def run(base, first, second):
    files = fingerprint(first)
    assert files == fingerprint(second)
    summary = json.loads((first/"results.json").read_bytes())
    assert summary["parent"] == PARENT
    assert sha256((first/"exports.json").read_bytes()).hexdigest() == summary["exports"]
    verify_model(summary, base)
    ledger = json.loads((first/"exports.json").read_bytes())
    raw = json_from(base/"paired-style-response-a/results.json", PARENT)
    refs = json_from(base/"clemons-frontal-warmth-a/exports.json", EXPORTS)["13"]["targets"]
    bounds = json_from(BOUNDS, REGIONS)
    total = 0
    for route, registry in ledger.items():
        name, group = route.split("/")
        source = rgb(base/"portrait-white-balance-choice-a/inputs"/f"{name}.png", refs[name])
        authored = group.startswith("author-")
        label = group.split("-")[1] if authored else group
        historic = raw["author"] if authored else raw["inputs"]
        for mode in ("legacy", "camera", "shrink"):
            pictures = {}
            for key, settings in registry.items():
                if authored:
                    measured = historic[label][key]["native"]["paired"]
                else:
                    case, variant = key.rsplit("-",1)
                    measured = historic[group][case][variant]["native"]["paired"]
                weights = settings["params"][mode]
                assert weights[0] == measured[0]
                if mode == "legacy":
                    np.testing.assert_allclose(weights, measured, rtol=1e-8, atol=1e-9)
                photo = read_image(settings["files"][mode], base, first)
                np.testing.assert_array_equal(photo, independent_grade(source, weights))
                pictures[key] = photo
                total += 1
            if authored:
                verify_author(pictures, summary["authors"][route][mode], name, label, bounds)
            else:
                intended = CONTROL["gros" if group == "gros" else "clemons"]
                expected = {role: independent_grade(source, setting) for role, setting in intended.items()}
                record = summary["groups"][route][mode]
                verify = [verify_scores(pictures, detail, expected, source, name, zone, bounds)
                          for zone, detail in record["zones"].items()]
                assert len(verify) and record["passed"] == all(x["passed"] for x in record["zones"].values())
    assert total == 198
    verified_gates(summary)
    print(f"Verified {len(files)} byte-identical artifacts and {total} full-size view references.")
    print(files["results.json"])


if __name__ == "__main__":
    parser = ArgumentParser(description=__doc__)
    for name in ("base","first","second"):
        parser.add_argument(name,type=Path)
    run(**vars(parser.parse_args()))
