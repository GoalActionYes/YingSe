"""Estimate capture nuisance from within-reference log-chroma differences."""

from argparse import ArgumentParser
from hashlib import sha256
from itertools import combinations
import json
from pathlib import Path
from time import monotonic

import numpy as np
from PIL import Image

from segment import SHA256 as SEGMENT_SHA, Segmenter


CAPTURE_REPORT = "e852ad639abff2bd8df348552a75946a92b790831a84b219b87bb108fffeb1c3"
GROS_REPORT = "0198b52a85999a5f04a7939742712dec26c1e29d31cdca96db32d08425beb0c7"
AUTHOR_RECEIPT = "96efebcc6fb0cdeda458d7e5bee4d8045f101da134d199ba1efdaf249b90b420"
GROUPS = ("clemons09", "clemons10", "gros2", "gros3", "gros4", "mairi")
MIN_ZONE = 256
RIDGE = .001
LIMIT = .12
BUDGET = 120


def digest(path):
    return sha256(path.read_bytes()).hexdigest()


def json_from(path, identity):
    if digest(path) != identity:
        raise ValueError(f"Changed report: {path}")
    return json.loads(path.read_bytes())


def save(path, pixels, mode=None):
    Image.fromarray(pixels, mode=mode).save(path)
    return digest(path)


def linear(pixels):
    v = pixels.astype(np.float64) / 255
    return np.where(v <= .04045, v / 12.92, ((v + .055) / 1.055) ** 2.4)


def encoded(values):
    v = np.clip(values, 0, 1)
    return np.rint(np.where(v <= .0031308, v * 12.92, 1.055 * v ** (1 / 2.4) - .055) * 255).astype(np.uint8)


def log_color(data):
    values = np.log(np.maximum(data, 1e-8))
    return values[..., [0, 2]] - values[..., 1, None]


def small(image):
    frame = Image.fromarray(image)
    frame.thumbnail((512, 512), Image.Resampling.BILINEAR)
    return np.asarray(frame)


def measurements(image, mask):
    data = log_color(linear(image))
    return np.stack([np.median(data[mask == i], axis=0) for i in (1, 2)])


def describe(segmenter, image):
    probabilities, _ = segmenter.predict(image)
    valid = np.all((image >= 16) & (image <= 239), axis=-1)
    skin = valid & (probabilities[..., 3] >= .7)
    background = valid & (image[..., 1] >= 128) & (probabilities[..., 0] >= .8)
    marks = np.where(skin, 1, np.where(background, 2, 0)).astype(np.uint8)
    counts = [int((marks == i).sum()) for i in (1, 2)]
    value = measurements(image, marks) if min(counts) >= MIN_ZONE else None
    return value, marks, counts


def contrast(measured):
    return measured[0] - measured[1]


def control():
    rgb = np.array([[.13, .16, .23], [.29, .17, .16], [.45, .35, .29], [.43, .48, .56]])
    scaled = rgb * np.array([1.08, .93, .88])
    before = log_color(rgb).reshape(2, 2, 2).mean(axis=1)
    after = log_color(scaled).reshape(2, 2, 2).mean(axis=1)
    np.testing.assert_allclose(contrast(before), contrast(after), rtol=0, atol=1e-14)
    if np.linalg.norm(after[1] - before[1]) <= .05:
        raise AssertionError("Common gain counterexample did not change absolute background color")


def selected_sources(base):
    clemons = base / "clemons-frontal-warmth-a"
    captures = json_from(clemons / "results.json", CAPTURE_REPORT)["inputs"]
    gros = base / "gros-local-editor-channel-v2"
    recorded = json_from(gros / "results.json", GROS_REPORT)["intake"]
    author = base / "portrait-white-balance-choice-a"
    receipt = json_from(author / "exports.json", AUTHOR_RECEIPT)["13"]["outputs"]["gros"]
    out = {name: {} for name in GROUPS}
    for key, record in captures.items():
        out["clemons" + key.split("-")[0]][key] = {state: (clemons / "inputs" / f"{key}-{state}.png", record[state])
                                                    for state in ("off", "on")}
    for key in ("2", "3", "4"):
        out["gros" + key] = {lamp: {"off": (gros / key / lamp / "off.png", recorded[key][lamp]["hashes"]["off"])}
                             for lamp in ("cold", "warm")}
    out["mairi"]["author_choice"] = {state: (author / "inputs" / f"{role}.png", receipt[role]["reference"])
                                    for state, role in (("off", "window"), ("on", "wall"))}
    if [len(group) for group in out.values()] != [5, 5, 2, 2, 2, 1]:
        raise ValueError("Changed declared input cohort")
    return out


def fit(groups):
    pairs = [[entry["off"]["value"] for entry in inner.values()] for inner in groups]
    if any(item is None for group in pairs for item in group):
        return None
    contrast_groups = [np.stack([contrast(item) for item in group]) for group in pairs]
    bg_groups = [np.stack([item[1] for item in group]) for group in pairs]
    x = np.concatenate([d - d.mean(axis=0) for d in contrast_groups])
    y = np.concatenate([d - d.mean(axis=0) for d in bg_groups])
    weights = np.linalg.solve(x.T @ x + RIDGE * np.eye(2), x.T @ y)
    return dict(weight=weights, center=np.concatenate(contrast_groups).mean(axis=0), singular=np.linalg.svd(x, compute_uv=False))


def prediction(model, values):
    if model is None or values is None:
        return None
    return np.clip((contrast(values) - model["center"]) @ model["weight"], -LIMIT, LIMIT)


def normalize(image, correction):
    if correction is None:
        return image.copy(), 0.
    factor = np.exp(np.array([-correction[0], 0., -correction[1]]))
    proposals = linear(image) * factor
    return encoded(proposals), float(np.any(proposals > 1., axis=-1).mean())


def span(array):
    return np.max(np.stack([np.linalg.norm(a - b, axis=1) for a, b in combinations(array, 2)]), axis=0)


def warm_difference(images, corrected):
    original = {state: small(row["image"]) for state, row in images.items()}
    changed = {state: small(image) for state, image in corrected.items()}
    masks = [row["mask"] == 1 for row in images.values()]
    common = np.logical_and.reduce(masks + [np.all((img >= 16) & (img <= 239), axis=-1)
                                            for img in changed.values()])
    count = int(common.sum())
    if count < MIN_ZONE:
        return dict(common=count, before=None, after=None, projection=None)
    shifts = []
    for states in (original, changed):
        before, after = (log_color(linear(states[state][common])) for state in ("off", "on"))
        shifts.append(np.median(after - before, axis=0))
    before, after = shifts
    squared = float(before @ before)
    projection = float(after @ before / squared) if squared >= .01**2 else None
    return dict(common=count, before=before.tolist(), after=after.tolist(), projection=projection)


def study(group, entries, train, out):
    masks, rows, before, after, absolute_style = {}, {}, [], [], []
    for name, images in entries.items():
        rows[name] = {}
        corrections = {}
        corrected = {}
        for state, record in images.items():
            image, measured, mask = (record[k] for k in ("image", "value", "mask"))
            correction = prediction(train, measured)
            corrections[state] = correction
            adjusted, clipped = normalize(image, correction)
            corrected[state] = adjusted
            readout = measurements(small(adjusted), mask) if measured is not None else None
            if state == "off" and correction is not None:
                before.append(measured)
                after.append(readout)
            tag = f"{group}-{name}-{state}"
            masks[tag] = save(out / f"{tag}-mask.png", mask)
            rows[name][state] = dict(input=record["source"], count=record["count"],
                                     measures=measured.tolist() if measured is not None else None,
                                     correction=correction.tolist() if correction is not None else None,
                                     after=readout.tolist() if readout is not None else None, clipped=clipped,
                                     png=save(out / f"{tag}-adjusted.png", adjusted))
        if len(corrections) == 2:
            first, second = corrections["off"], corrections["on"]
            change = (float(np.abs(second - first).max()) if first is not None and second is not None else None)
            absolute_style.append(dict(state=name, correction_change=change, **warm_difference(images, corrected)))
    spread = None
    if len(before) == len(entries) and len(before) >= 2:
        original, corrected = span(before), span(after)
        spread = dict(before=original.tolist(), after=corrected.tolist(),
                      ratio=[float(b / a) if a > 1e-6 else None for a, b in zip(original, corrected)])
    return dict(states=rows, mask_hashes=masks, span=spread, style_change=absolute_style)


def run(base, out):
    start = monotonic()
    control()
    out.mkdir()
    inputs = selected_sources(base)
    model = Segmenter()
    try:
        entries = {}
        for group, cases in inputs.items():
            entries[group] = {}
            for case, states in cases.items():
                entries[group][case] = {}
                for state, (path, sha) in states.items():
                    if digest(path) != sha:
                        raise ValueError(f"Changed image: {path}")
                    with Image.open(path) as frame:
                        if frame.format != "PNG" or frame.mode != "RGB":
                            raise ValueError(f"Expected RGB PNG: {path}")
                        image = np.asarray(frame)
                    value, mask, count = describe(model, small(image))
                    entries[group][case][state] = dict(image=image, source=sha, value=value, mask=mask, count=count)
    finally:
        model.close()

    folds = {name: [entries[other] for other in GROUPS[:2] if other != name] for name in GROUPS}
    fits = {name: fit(folds[name]) for name in GROUPS}
    result = {name: study(name, entries[name], fits[name], out) for name in GROUPS}
    fits = {name: {key: value.tolist() for key, value in item.items()} if item is not None else None
            for name, item in fits.items()}
    ratios = {name: row["span"]["ratio"] if row["span"] else None for name, row in result.items()}
    clemons = all(ratios[name] is not None and all(r is not None and r <= .85 for r in ratios[name]) for name in GROUPS[:2])
    gros = sum(ratios[name] is not None and all(r is not None and r < 1 for r in ratios[name]) for name in GROUPS[2:5]) >= 2
    stable = all(ratios[name] is not None and all(r is not None and r <= 1.10 for r in ratios[name]) for name in GROUPS[:5])
    styles = all(item["correction_change"] is not None and item["correction_change"] <= .015
                 and item["projection"] is not None and .85 <= item["projection"] <= 1.15
                 for name in GROUPS[:2] for item in result[name]["style_change"])
    real_author = result["mairi"]["style_change"][0]
    author_supported = real_author["correction_change"] is not None and real_author["projection"] is not None
    gates = dict(clemons=clemons, gros=gros, no_worse_over_10_percent=stable, mild_warmth_preserved=styles,
                 author_supported=author_supported,
                 author_no_material_change=author_supported and real_author["correction_change"] <= .015
                 and .85 <= real_author["projection"] <= 1.15)
    if monotonic() - start > BUDGET:
        raise TimeoutError("Reference preflight exceeded its budget")
    script = Path(__file__)
    report = dict(gates=gates, segmentation=SEGMENT_SHA, fits=fits, groups=result, script=digest(script),
                  protocol=digest(script.with_name("reference-relative-cast-protocol.md")))
    (out / "results.json").write_text(json.dumps(report, indent=2) + "\n", encoding="utf-8")
    print(json.dumps(gates), flush=True)


if __name__ == "__main__":
    parser = ArgumentParser(description=__doc__)
    parser.add_argument("base", type=Path)
    parser.add_argument("out", type=Path)
    args = parser.parse_args()
    run(args.base, args.out)
