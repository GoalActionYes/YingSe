"""Test a signal-dependent noise slope on equal-brightness exposure pairs."""

from argparse import ArgumentParser
from collections import defaultdict
import csv
from hashlib import sha256
from io import BytesIO, StringIO
from pathlib import Path
from shutil import copyfile
from time import monotonic
from zipfile import ZipFile

import numpy as np
from PIL import Image

from audit_dast_example import SHA256 as DAST_SHA, capture_key
from probe_camera_exposure_direction import INTAKE, camera_pairs
from probe_exposure_residual_selection import author_check, checks, sources
from probe_paired_style_axis_control import CONTROL, look_at
from probe_paired_style_response import EXPORTS, REGIONS, grade, read_photo, recode
from probe_reference_relative_cast import encoded, linear
from probe_repid_preference_exposure import grades, path_table
from probe_target_mirror_chroma import checked_json, checked_rgb, digest, json_to, panel
from verify_clemons_frontal_warmth import BOUNDS


PROTOCOL = Path(__file__).with_name("reference-exposure-noise-slope-protocol.md")
PARENT = "800afcf50b9b834154cdf95810681e9f896df504083811927820c190c06fcb56"
BANDS = (.025, .065, .14, .25, .42, .68)
METRICS = ("slope", "power_per_signal")
CODECS = ("native", "jpeg92")


def read_signal(green):
    height, width = (size // 8 for size in green.shape)
    tiles = green[:height * 8, :width * 8].reshape(height, 8, width, 8).transpose(0, 2, 1, 3)
    tiles = tiles.reshape(-1, 8, 8)
    centers = tiles.mean(axis=(1, 2))
    quadrants = tiles.reshape(-1, 2, 4, 2, 4).mean(axis=(2, 4))
    texture = quadrants.std(axis=(1, 2))
    hh = (tiles[:, ::2, ::2] + tiles[:, 1::2, 1::2]
          - tiles[:, ::2, 1::2] - tiles[:, 1::2, ::2]) / 2
    power = np.mean(hh**2, axis=(1, 2))
    valid = (tiles.min(axis=(1, 2)) > .005) & (tiles.max(axis=(1, 2)) < .92)
    rows, rates = [], []
    for left, right in zip(BANDS[:-1], BANDS[1:]):
        ids = np.flatnonzero(valid & (centers >= left) & (centers < right))
        count = len(ids) * 3 // 10
        if count < 12:
            continue
        selected = ids[np.argsort(texture[ids], kind="stable")[:count]]
        x, y = float(np.median(centers[selected])), float(np.median(power[selected]))
        rows.append(dict(signal=x, power=y, tiles=count))
        rates.extend((power[selected] / centers[selected]).tolist())
    result = dict(bands=rows, slope=None, intercept=None, power_per_signal=None)
    if len(rows) < 3:
        return result
    x, y = np.array([(row["signal"], row["power"]) for row in rows]).T
    slope, offset = np.linalg.lstsq(np.column_stack((x, np.ones(len(x)))), y, rcond=None)[0]
    if offset < 0:
        slope, offset = float((x @ y) / (x @ x)), 0.
    rate = float(np.median(rates))
    return dict(result, slope=float(slope) if slope > 0 else None, intercept=float(offset),
                power_per_signal=rate if rate > 0 else None)


def controls():
    rng = np.random.default_rng(1205)
    lamps = np.tile(np.linspace(.035, .6, 60), (40, 1))
    same_mean = np.repeat(np.repeat(lamps, 8, axis=0), 8, axis=1)
    conversion, gain = 12000., .60
    optical = rng.poisson(same_mean * conversion) / conversion
    altered = rng.poisson(same_mean * conversion / gain) / conversion * gain
    a, b = read_signal(optical), read_signal(altered)
    mean_difference = float(abs(optical.mean() - altered.mean()))
    ratio = b["slope"] / a["slope"]
    assert .45 <= ratio <= .75 and mean_difference < .001
    assert read_signal(same_mean)["slope"] is None
    return dict(optical=a, digital=b, slope_ratio=ratio, mean_difference=mean_difference)


def full_dast(source):
    if digest(source) != DAST_SHA:
        raise ValueError("Unexpected DAST archive")
    with ZipFile(source) as archive:
        files = {capture_key(path): path for path in archive.namelist()
                 if path.startswith("example-data/") and path.lower().endswith(".jpg")}
        ledger = archive.read("example-data/example_overview.csv").decode("utf-8-sig")
        groups = defaultdict(lambda: defaultdict(list))
        for row in csv.reader(StringIO(ledger), delimiter=";"):
            if row[8] and row[9]:
                groups[int(row[0]), row[8]][row[9]].append(capture_key(row[3]))
        pairs = []
        for _, labels in sorted(groups.items()):
            if not {"optimal", "ue1", "ue2", "oe1", "oe2"} <= labels.keys():
                continue
            photos = []
            for mode in ("optimal", "ue1"):
                with Image.open(BytesIO(archive.read(files[sorted(labels[mode])[0]]))) as image:
                    photos.append(np.asarray(image.convert("RGB")))
            pairs.append(tuple(photos))
    if len(pairs) != 5:
        raise ValueError("Expected the recorded five pairs")
    return {f"dast-{i}": pair for i, pair in enumerate(pairs, start=1)}


def matched(normal, dim):
    def central_green(image):
        h, w = image.shape[:2]
        return float(np.median(image[h//10:h-h//10, w//10:w-w//10, 1]))

    start, end = (central_green(item) for item in (normal, dim))
    gain = float(np.log(linear(np.array(end)) / linear(np.array(start))))
    digital = encoded(linear(normal) * np.exp(gain))
    value = central_green(digital)
    if start - end <= 2 or abs(value - end) > 2:
        raise ValueError("Fixed optical and digital exposure comparison did not match")
    return digital, dict(log_gain=gain, green_median=[start, end, value],
                         source_dimensions=[list(normal.shape[:2]), list(dim.shape[:2])])


def observation(image):
    return read_signal(linear(image[..., 1]))


def camera_archive(base, reverse):
    archive = camera_pairs(base)
    archive["dast"] = full_dast(base / "dast-example-v1/example-data.zip")
    result = {}
    for family, pairs in sorted(archive.items(), reverse=reverse):
        rows = {}
        for name, (normal, dark) in sorted(pairs.items(), reverse=reverse):
            altered, match = matched(normal, dark)
            photos = {"camera": dark, "digital": altered}
            rows[name] = dict(match=match, native={key: observation(img) for key, img in photos.items()},
                              jpeg92={key: observation(recode(img)) for key, img in photos.items()},
                              image_sha256={key: sha256(img.tobytes()).hexdigest() for key, img in photos.items()})
        result[family] = dict(sorted(rows.items()))
    return dict(sorted(result.items()))


def calibration(rows, feature):
    readings = {}
    for role in ("camera", "digital"):
        values = [row["native"][role][feature] for row in rows.values()]
        available = [v for v in values if v is not None]
        readings[role] = float(np.median(available)) if len(available) >= 2 else None
    camera, digital = (readings[r] for r in ("camera", "digital"))
    threshold = float(np.sqrt(camera * digital)) if None not in (camera, digital) and camera >= 1.1 * digital else None
    return dict(readings=readings, threshold=threshold)


def decide(value, cut):
    if value is None or cut is None or value == cut:
        return "uncertain"
    return "digital" if value < cut else "camera"


def cross_check(archive, calibrations):
    checks = {}
    for family, cases in archive.items():
        other = "phone" if family == "dast" else "dast"
        comparisons = {}
        for feature in METRICS:
            threshold = calibrations[other][feature]["threshold"]
            by_codec = {}
            for codec in CODECS:
                predictions = {key: {role: decide(value[feature], threshold) for role, value in row[codec].items()}
                               for key, row in cases.items()}
                correct = sum(result == {"camera": "camera", "digital": "digital"}
                              for result in predictions.values())
                by_codec[codec] = dict(correct_pairs=correct, count=len(cases),
                                       passed=correct >= .75 * len(cases), predictions=predictions)
            comparisons[feature] = by_codec
        checks[family] = comparisons
    return checks


def choices(value, calibrations):
    paths, calls = {}, {}
    for feature in METRICS:
        calls[feature] = {family: decide(value[feature], row[feature]["threshold"])
                          for family, row in calibrations.items()}
        paths[feature] = "zero" if all(call == "camera" for call in calls[feature].values()) else "luminance"
    return paths, calls


def select_product(base, out, calibrations):
    root = base / "exposure-residual-selection-20261205-a"
    previous = checked_json(root / "results.json", PARENT)
    controlled, real = sources(base)
    inputs = {**controlled, **{key: {"": states} for key, states in real.items()}}
    stats = {family: {(f"{case}-{role}" if case else role): observation(rgb)
                      for case, states in cases.items() for role, rgb in states.items()}
             for family, cases in inputs.items()}
    receipts, comparisons = {}, {}
    for name, rows in sorted(previous["exports"].items()):
        for group, items in sorted(rows.items()):
            authored = group in real
            paths, hashes = path_table(root / name / group, items, authored)
            folder = out / name / group
            outputs, exported = {mode: {} for mode in METRICS}, {}
            for key, options in sorted(paths.items()):
                verdict, calls = choices(stats[group][key], calibrations)
                views = {mode: checked_rgb(path, hashes[key][mode]) for mode, path in options.items()}
                row = {}
                for feat, action in verdict.items():
                    file = folder / feat / f"{key}.png"
                    file.parent.mkdir(parents=True, exist_ok=True)
                    copyfile(options[action], file)
                    row[feat] = dict(selected=action, sha256=digest(file), classifications=calls[feat])
                    if row[feat]["sha256"] != hashes[key][action]:
                        raise ValueError("Frozen output was not reproduced")
                    outputs[feat][key] = views[action]
                exported[key] = row
            receipts[f"{name}/{group}"] = exported
            comparisons[name, group] = outputs
    return previous, receipts, comparisons, stats


def score(base, previous, comparisons):
    bounds = checked_json(BOUNDS, REGIONS)
    identities = checked_json(base / "clemons-frontal-warmth-a/exports.json", EXPORTS)["13"]["targets"]
    results = {}
    for (name, group), alternatives in comparisons.items():
        original = read_photo(base / "portrait-white-balance-choice-a/inputs" / f"{name}.png", identities[name])
        same = decode_same(base, name)
        np.testing.assert_array_equal(same, original)
        rows = {}
        for method, flat in alternatives.items():
            if group in ("warmth", "exposure"):
                zones = ("cheek",) if name == "linus" else ("cheek_left", "cheek_right")
                values = author_check(flat, name, group, zones, bounds)
                rows[method] = dict(scores=values, passed=all(row["passed"] for row in values.values()))
                continue
            control = previous["results"][name][group]["scores"]["luminance"]
            rules = CONTROL["gros" if group == "gros" else "clemons"]
            expected = {role: grade(original, params) for role, params in rules.items()}
            frames = grades(flat)
            values = {zone: look_at(frames, expected, original, name, zone, bounds) for zone in control}
            lost = sorted(key for key, flag in checks(control).items() if flag and not checks(values)[key])
            rows[method] = dict(scores=values, passed=all(row["passed"] for row in values.values()), lost=lost)
        results[f"{name}/{group}"] = rows
    return results


def decode_same(base, name):
    with Image.open(base / "exposure-residual-selection-20261205-a" / name / "same.png") as photo:
        return np.asarray(photo.convert("RGB"))


def run(base, out, reverse):
    start = monotonic()
    synthetic = controls()
    camera = camera_archive(base, reverse)
    fitted = {family: {metric: calibration(rows, metric) for metric in METRICS}
              for family, rows in camera.items()}
    cross = cross_check(camera, fitted)
    out.mkdir(parents=True)
    previous, receipts, alternatives, readouts = select_product(base, out, fitted)
    json_to(out / "predictions.json", receipts)
    results = score(base, previous, alternatives)
    rolled = {}
    for feat in METRICS:
        authored = [rows[feat]["passed"] for key, rows in results.items() if key.endswith(("/exposure", "/warmth"))]
        relevant = [rows[feat] for key, rows in results.items() if not key.endswith(("/exposure", "/warmth"))]
        lost = sum(len(row["lost"]) for row in relevant)
        groups = sum(row["passed"] for row in relevant)
        selected = sum(row[feat]["selected"] == "zero" for case in receipts.values() for row in case.values())
        gate = all(row[feat][codec]["passed"] for row in cross.values() for codec in CODECS)
        rolled[feat] = dict(camera_gate=gate, authored=sum(authored), full_groups=groups, lost=lost,
                            zero_selected=selected,
                            advance=gate and sum(authored) == 4 and groups >= 4 and lost == 0
                            and results["linus/gros"][feat]["passed"])
    focus = alternatives["linus", "gros"]
    frame = "gros2-warm-dark"
    before = base / "exposure-residual-selection-20261205-a/linus/gros"
    parent_hash = previous["exports"]["linus"]["gros"]["gros2-warm"]["dark"]
    matches = {name: checked_rgb(before / name / f"{frame}.png", parent_hash[name])
               for name in ("luminance", "zero", "residual")}
    board = panel(out / "compare.png", {"Gros warm dark": {**matches, **{key: row[frame] for key, row in focus.items()}}})
    if monotonic() - start > 240:
        raise TimeoutError("The fixed four-minute budget was reached")
    json_to(out / "results.json", dict(protocol_sha256=digest(PROTOCOL), parent=PARENT, phone_intake=INTAKE,
                                      dast_source=DAST_SHA, controls=synthetic, camera=camera,
                                      calibrations=fitted, cross_checks=cross, rolled=rolled,
                                      reports=results, reference_readouts=readouts, board_sha256=board))
    print(rolled, flush=True)
    print(f"Elapsed {monotonic() - start:.2f}s", flush=True)


if __name__ == "__main__":
    parser = ArgumentParser(description=__doc__)
    parser.add_argument("base", type=Path)
    parser.add_argument("out", type=Path)
    parser.add_argument("--reverse", action="store_true")
    run(**vars(parser.parse_args()))
