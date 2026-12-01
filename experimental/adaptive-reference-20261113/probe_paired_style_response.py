"""Fit signed warmth and exposure from controlled pairs, then render from the target."""

from argparse import ArgumentParser
from hashlib import sha256
from io import BytesIO
from itertools import product, combinations
import json
from pathlib import Path
from time import monotonic

import numpy as np
from PIL import Image, ImageOps

from probe_reference_relative_cast import digest, encoded, json_from, linear, selected_sources
from verify_clemons_frontal_warmth import BOUNDS, WEIGHTS, crop, project_color, rgb, strength_mix


INDEX = "1e6483124eb12cebcec8222a02029fc08ccd88ac5e28ad1905d2ad162cd91834"
EXPORTS = "9d2cad6607dbaee560d0f10d91f87be5d981f0c7cb32cd847f8445fd7c166684"
HISTORY = "e852ad639abff2bd8df348552a75946a92b790831a84b219b87bb108fffeb1c3"
AUTHORED_TONE = "d756aaf356d7ccd57cd724419061b2739f3f1f3e30e5e84beb1013d5ebb54a73"
REGIONS = "0f8508e2b6d195d5c42a5e145590435d3c9f4247883170cf52bf3679ccdad88a"
ARM_NAMES = ("absolute", "paired")
IMAGE_VARIANTS = ("native", "jpeg92")
LABELS = np.array(list(product((-.16, 0., .16), (-.24, 0., .24))))
IDENTITY = 4
WARMTH = -np.log(.907896471825135)
LIMITS = np.array([.025, .04])


def transform(pixels, parameters):
    warmth, exposure = parameters
    return encoded(linear(pixels) * np.exp([exposure, exposure, exposure - warmth]))


def preview(frame):
    image = Image.fromarray(frame)
    image.thumbnail((144, 144), Image.Resampling.BILINEAR)
    return np.asarray(image)


def recode(frame):
    stream = BytesIO()
    Image.fromarray(frame).save(stream, "JPEG", quality=92, subsampling=0)
    stream.seek(0)
    with Image.open(stream) as image:
        return np.asarray(image.convert("RGB"))


def features(frame):
    green = frame[..., 1]
    eligible = ((frame >= 16) & (frame <= 239)).all(axis=-1) & (green >= 48) & (green <= 225)
    count = np.count_nonzero(eligible)
    if count < max(256, .05 * eligible.size):
        return None
    channels = np.log(linear(frame[eligible]))
    data = channels[:, (0, 2, 1)]
    data[:, :2] -= data[:, 2, None]
    levels = np.quantile(data, (.1, .3, .5, .7, .9), axis=0).ravel()
    low, high = np.quantile(data[:, 2], (1/3, 2/3))
    contrast = np.median(data[data[:, 2] >= high, :2], axis=0) - np.median(data[data[:, 2] <= low, :2], axis=0)
    centered = data - data.mean(axis=0)
    products = centered.T @ centered
    denom = np.sqrt(np.outer(products.diagonal(), products.diagonal()))
    correlation = np.divide(products, denom, out=np.zeros_like(products), where=denom > 0)
    return np.concatenate((levels, contrast, correlation[np.triu_indices(3, 1)]))


def training_set(base):
    root = base / "clemons-light-source-v1"
    rows = json_from(root / "preview-index.json", INDEX)["previews"]
    records, selected, rejected = [], [], []
    for name, file, error in rows:
        person = name.split("/")[1]
        if person in ("09", "10"):
            continue
        if error is not None:
            raise ValueError(f"Missing preview: {name}")
        path = root / "previews" / file
        records.append([name, digest(path)])
        with Image.open(path) as source:
            image = ImageOps.fit(source.convert("RGB"), (96, 144), Image.Resampling.BILINEAR)
        pixels = np.asarray(image)
        readings = [features(recode(transform(pixels, weights))) for weights in LABELS]
        if any(row is None for row in readings):
            rejected.append(name)
        else:
            selected.append(readings)
    assert len(records) == 455 and len({name.split('/')[1] for name, _ in records}) == 18
    retained = {name.split('/')[1] for name, _ in records if name not in rejected}
    if len(retained) != 18 or len(selected) < .9 * len(records):
        raise ValueError("Not enough fully supported training pairs")
    return np.array(selected), dict(counts=[len(records), len(selected)], rejected=rejected,
                                    sha256=sha256(json.dumps(records, separators=(",", ":")).encode()).hexdigest())


def fit(samples):
    data = samples.reshape(-1, samples.shape[-1])
    center = data.mean(axis=0)
    deviation = np.maximum(data.std(axis=0), .001)
    z = (data - center) / deviation
    desired = np.tile(LABELS, (len(samples), 1))
    gram = z.T @ z / len(z) + .01 * np.eye(z.shape[1])
    values = z.T @ desired / len(z)
    normalized = z.reshape(samples.shape)
    diffs = (normalized - normalized[:, IDENTITY:IDENTITY+1]).reshape(z.shape)
    extra_gram = diffs.T @ diffs / len(diffs)
    extra_rhs = diffs.T @ desired / len(diffs)
    baseline = np.linalg.solve(gram, values)
    paired = np.linalg.solve(gram + extra_gram, values + extra_rhs)
    return center, deviation, dict(zip(ARM_NAMES, (baseline, paired)))


def predict(frame, model):
    center, deviation, params = model
    readings = features(frame)
    if readings is None:
        return {name: None for name in params}
    vector = (readings - center) / deviation
    bound = LABELS.max(axis=0)
    return {name: np.clip(vector @ slopes, -bound, bound).tolist() for name, slopes in params.items()}


def read_photo(path, identity):
    return rgb(path, identity).astype(np.uint8)


def readouts(pixels, model):
    native = preview(pixels)
    return dict(native=predict(native, model), jpeg92=predict(recode(native), model))


def developed_sources(base, model):
    cases = selected_sources(base)
    evidence = {}
    for group in ("clemons09", "clemons10"):
        evidence[group] = {key: {role: readouts(read_photo(*value), model) for role, value in photos.items()}
                           for key, photos in cases[group].items()}
    evidence["gros"] = {}
    for source in ("gros2", "gros3", "gros4"):
        for light, off in cases[source].items():
            original = read_photo(*off["off"])
            prototypes = {"off": original, "on": transform(original, (.1, 0.)), "dark": transform(original, (0., -.14))}
            evidence["gros"][f"{source}-{light}"] = {key: readouts(image, model) for key, image in prototypes.items()}
    return evidence, cases["mairi"]["author_choice"]


def counts(group, kind, arm, codec):
    checks = {"off": 0, "warm": 0}
    if kind == "gros":
        checks["dark"] = 0
    for case in group.values():
        off = case["off"][codec][arm]
        on = case["on"][codec][arm]
        if off is None:
            continue
        checks["off"] += bool(np.all(np.abs(off) <= LIMITS))
        if on is not None:
            shift = np.array(on) - off
            warmth = .1 if kind == "gros" else WARMTH
            checks["warm"] += bool(.75 <= shift[0] / warmth <= 1.25 and abs(shift[1]) <= LIMITS[1])
        if kind == "gros" and case["dark"][codec][arm] is not None:
            shift = np.array(case["dark"][codec][arm]) - off
            checks["dark"] += bool(.75 <= shift[1] / -.14 <= 1.25 and abs(shift[0]) <= LIMITS[0])
    return checks


def author_sets(base, warmth):
    tone = base / "portrait-author-tonal-a"
    measured = json_from(tone / "results.json", AUTHORED_TONE)["exports"]["13"]
    files = {when: (tone / "inputs" / f"{role}.png", measured["outputs"]["gros"][role]["reference"])
             for when, role in (("off", "first"), ("on", "second"))}
    return {"warmth": warmth, "exposure": files}


def grade(target, choice):
    if choice is None or not any(choice):
        return target.copy()
    styled = transform(target, choice)
    return np.rint((target.astype(np.float32) / 255 * .2 + styled.astype(np.float32) / 255 * .8) * 255).astype(np.uint8)


def put(path, array):
    path.parent.mkdir(parents=True, exist_ok=True)
    Image.fromarray(array).save(path)
    return digest(path)


def examine(target, arms, name, zone, bounds):
    source = crop(target.astype(np.int32), name, zone, bounds)
    expected = strength_mix(source)
    desired = project_color(expected - source)
    used = []
    off = []
    warming = {}
    endpoints = []
    for key, shots in arms.items():
        a, b = [crop(image.astype(np.int32), name, zone, bounds) for image in shots]
        measured = project_color(b - a)
        fraction = float(np.vdot(desired, measured) / np.vdot(desired, desired)) if np.abs(desired).mean() >= 1. else None
        error = float(np.abs(measured - desired).mean())
        warming[key] = dict(fraction=fraction, mae=error, passed=bool(fraction is not None and .75 <= fraction <= 1.25 and error <= 3.))
        used.extend((a, b))
        off.append(a)
        endpoints.extend((float(np.abs(a-source).mean()), float(np.abs(b-expected).mean())))
    common = float(np.all([(item >= 16) & (item <= 239) for item in used], axis=(0, 3)).mean())
    drift = max(float(np.abs(project_color(a-b)).mean()) for a, b in combinations(off, 2))
    return dict(warming=warming, common=common, capture_drift=drift, absolute_mae=max(endpoints),
                passed=all(row["passed"] for row in warming.values()) and common >= .5 and drift <= 3.)


def render(base, destination, data, author_data):
    archive = base / "clemons-frontal-warmth-a"
    exports = json_from(archive / "exports.json", EXPORTS)["13"]
    previous = json_from(archive / "results.json", HISTORY)
    bounds = json_from(BOUNDS, REGIONS)
    results = {}
    for name in ("gros", "linus"):
        target = read_photo(base / "portrait-white-balance-choice-a/inputs" / f"{name}.png", exports["targets"][name])
        np.testing.assert_array_equal(grade(target, (WARMTH, 0.)), strength_mix(target.astype(np.int32)))
        zones = ["cheek"] if name == "linus" else ["cheek_left", "cheek_right", "screen_left", "screen_right"]
        results[name] = {}
        for group in ("clemons09", "clemons10"):
            folder = destination / name / group
            results[name][group] = {}
            for arm in ARM_NAMES:
                records, candidates = {}, {}
                for key, row in data[group].items():
                    candidates[key] = []
                    for role in ("off", "on"):
                        pixels = grade(target, row[role]["native"][arm])
                        if arm == "paired":
                            records[f"{key}-{role}"] = put(folder / f"{key}-{role}.png", pixels)
                        candidates[key].append(pixels)
                scores = {zone: examine(target, candidates, name, zone, bounds) for zone in zones}
                lost = [zone for zone in zones if any(record["passed"] and not scores[zone]["warming"][key]["passed"]
                        for key, record in previous["scores"][name][group[-2:]]["13"][zone]["styles"].items())]
                results[name][group][arm] = dict(hashes=records, scores=scores, lost_style_zones=lost,
                                                passed=all(row["passed"] and row["absolute_mae"] <= 3. for row in scores.values()))
        for kind, values in author_data.items():
            rendered = {when: grade(target, codecs["native"]["paired"]) for when, codecs in values.items()}
            hashes = {role: put(destination / name / kind / f"{role}.png", image) for role, image in rendered.items()}
            delta = np.subtract(rendered["on"], rendered["off"], dtype=np.int16)
            valid = np.all([(item >= 16) & (item <= 239) for item in rendered.values()], axis=(0, 3))
            read = {}
            for zone in zones:
                a = crop(rendered["off"], name, zone, bounds)
                change = crop(delta, name, zone, bounds)[crop(valid, name, zone, bounds)]
                coverage = len(change) / (a.shape[0] * a.shape[1])
                if len(change):
                    measured = change[:, 0] - change[:, 2] if kind == "warmth" else change @ WEIGHTS / 10000
                    read[zone] = dict(coverage=coverage, delta=float(np.median(measured)))
                else:
                    read[zone] = dict(coverage=0., delta=None)
            results[name][kind] = dict(hashes=hashes, delta_luma=float(np.median(delta @ WEIGHTS) / 10000),
                                       delta_rb=float(np.median(delta[..., 0] - delta[..., 2])), regions=read)
    return results


def precheck(totals, data, authored, rendered):
    outcomes = {arm: {} for arm in ARM_NAMES}
    for group, codec_values in totals.items():
        for arm in ARM_NAMES:
            for key in codec_values["native"][arm]:
                outcomes[arm][group + "/" + key] = all(codec_values[codec][arm][key] >= .75 * len(data[group])
                                                         for codec in IMAGE_VARIANTS)
    author_directions = {}
    for kind, rows in authored.items():
        direction, axis = (1., 0) if kind == "warmth" else (-1., 1)
        author_directions[kind] = {}
        for codec in IMAGE_VARIANTS:
            a, b = (rows[key][codec]["paired"] for key in ("off", "on"))
            author_directions[kind][codec] = a is not None and b is not None and direction * (b[axis] - a[axis]) > 0.
    baselines, paired = (outcomes[arm] for arm in ARM_NAMES)
    regions = [value[key]["paired"] for value in rendered.values() for key in ("clemons09", "clemons10")]
    passing_groups = sum(value["passed"] for value in regions)
    lost_zones = sum(len(value["lost_style_zones"]) for value in regions)
    author_renders_passed = all(value["coverage"] >= .5 and sign * value["delta"] >= 1.
                               for row in rendered.values() for kind, sign in (("warmth", 1.), ("exposure", -1.))
                               for zone, value in row[kind]["regions"].items() if zone.startswith("cheek"))
    return dict(outcomes=outcomes, author_directions=author_directions, passing_groups=passing_groups, lost_zones=lost_zones,
                author_renders_passed=author_renders_passed,
                passed=(all(paired.values()) and any(paired[key] and not baselines[key] for key in paired)
                        and all(good for item in author_directions.values() for good in item.values())
                        and passing_groups > 0 and lost_zones == 0 and author_renders_passed))


def run(base, output):
    begin = monotonic()
    training, enrollment = training_set(base)
    model = fit(training)
    table, warmer = developed_sources(base, model)
    authored = {kind: {role: readouts(read_photo(*photo), model) for role, photo in pair.items()}
                for kind, pair in author_sets(base, warmer).items()}
    totals = {group: {codec: {arm: counts(states, group, arm, codec) for arm in ARM_NAMES} for codec in IMAGE_VARIANTS}
              for group, states in table.items()}
    output.mkdir()
    rendered = render(base, output, table, authored)
    if monotonic() - begin > 180:
        raise TimeoutError("Paired style CPU trial exceeded its budget")
    report = dict(enrollment=enrollment, inputs=table, author=authored, checks=totals, rendered=rendered,
                  gates=precheck(totals, table, authored, rendered))
    with (output / "results.json").open("x", encoding="utf-8", newline="\n") as stream:
        json.dump(report, stream, indent=2, allow_nan=False)
        stream.write("\n")
    print(json.dumps(totals), flush=True)


if __name__ == "__main__":
    parser = ArgumentParser(description=__doc__)
    parser.add_argument("base", type=Path)
    parser.add_argument("output", type=Path)
    args = parser.parse_args()
    run(args.base, args.output)
