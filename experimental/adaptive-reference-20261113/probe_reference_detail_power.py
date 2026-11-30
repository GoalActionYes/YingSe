"""Test whether display-RGB detail energy distinguishes two fixed warming edits."""

from argparse import ArgumentParser
from hashlib import sha256
from io import BytesIO
import json
from pathlib import Path

import numpy as np
from PIL import Image, __version__ as pillow_version

from probe_reference_relative_cast import digest, encoded, json_from, linear, selected_sources


PALETTE_RECEIPT = "f90582a38b624a91b89d354b1bb80e156726657e6d8e720d88bdbb5fa755cc3f"
ENCODINGS = {"png": None, "jpeg92": (92, 0), "jpeg70": (70, 2)}
FAMILIES = ("clemons", "gros")
FEATURES = ("detail", "center")
MIN_RATE = .75


def enroll(base):
    sources = selected_sources(base)
    clemons = {**sources["clemons09"], **sources["clemons10"]}
    archive = base / "partial-palette-transport-a"
    rows = json_from(archive / "exports.json", PALETTE_RECEIPT)["outputs"]["gros"]
    gros = {}
    for lamp in ("base", "captured"):
        gros[lamp] = {}
        for state, look in (("off", "off"), ("on", "golden-hour")):
            label = f"{lamp}-{look}"
            gros[lamp][state] = (archive / "source" / "gros" / f"{label}.png", rows[label]["reference"])
    return {"clemons": clemons, "gros": gros, "mairi": sources["mairi"]}


def encoded_pixels(image, encoding):
    if encoding is None:
        return np.asarray(image)
    quality, subsampling = encoding
    stream = BytesIO()
    image.save(stream, "JPEG", quality=quality, subsampling=subsampling)
    stream.seek(0)
    with Image.open(stream) as decoded:
        return np.asarray(decoded.convert("RGB"))


def responses(blocks):
    mean = blocks.mean(axis=1)
    first, second, third, fourth = np.moveaxis(blocks, 1, 0)
    diagonal = (first - second - third + fourth) / 2
    return mean, diagonal * diagonal / mean


def summarize(blocks):
    mean, energy = responses(blocks)
    power = np.minimum(energy, np.quantile(energy, .95, axis=0)).mean(axis=0)
    detail = float(np.log(power[1] / power[2])) if min(power[1:]) > 0 else None
    center = float(-np.median(np.log(mean[:, 2] / mean[:, 1])))
    return {"detail": detail, "center": center, "power": power.tolist()}


def readout(pixels):
    height, width, channels = pixels.shape
    blocks = pixels[:height // 2 * 2, :width // 2 * 2].reshape(height // 2, 2, width // 2, 2, channels)
    blocks = blocks.transpose(0, 2, 1, 3, 4).reshape(-1, 4, 3)
    green = blocks[..., 1]
    average = green.mean(axis=1)
    flat = (np.ptp(green, axis=1) <= 6) & (average >= 64) & (average <= 223)
    eligible = flat & ((blocks >= 16) & (blocks <= 239)).all(axis=(1, 2))
    count = int(eligible.sum())
    result = {"detail": None, "center": None, "power": None, "coverage": [count, len(blocks)]}
    if count >= 512 and count / len(blocks) >= .02:
        result.update(summarize(linear(blocks[eligible])))
    return result


def read_states(base, groups):
    records = {}
    for name, cases in groups.items():
        records[name] = {}
        for case, states in cases.items():
            by_state = {}
            for state, (path, identity) in states.items():
                if digest(path) != identity:
                    raise ValueError(f"Changed frozen reference: {path}")
                with Image.open(path) as frame:
                    image = frame.convert("RGB")
                readings = {}
                for codec, options in ENCODINGS.items():
                    pixels = encoded_pixels(image, options)
                    readings[codec] = {"pixels_sha256": sha256(pixels.tobytes()).hexdigest(), **readout(pixels)}
                by_state[state] = {"input": path.relative_to(base).as_posix(), "input_sha256": identity,
                                   "size": image.size, "scores": readings}
            if by_state["off"]["size"] != by_state["on"]["size"]:
                raise ValueError(f"Unequal reference dimensions: {name}/{case}")
            records[name][case] = by_state
    return records


def values(group, codec, feature):
    return [[case[state]["scores"][codec][feature] for state in ("off", "on")] for case in group.values()]


def rates(rows, cutoff):
    positive = sum(cutoff is not None and on is not None and on > cutoff for _, on in rows)
    negative = sum(cutoff is not None and off is not None and off <= cutoff for off, _ in rows)
    ordered = sum(off is not None and on is not None and on > off for off, on in rows)
    n = len(rows)
    return {"on": positive, "off": negative, "ordered": ordered, "n": n}


def calibrate(rows):
    observed = sorted({value for pair in rows for value in pair if value is not None})
    if not observed:
        return {"cutoff": None, "best_training": rates(rows, None)}
    candidates = [float(np.nextafter(observed[0], -np.inf))]
    candidates.extend((a + b) / 2 for a, b in zip(observed, observed[1:]))
    candidates.append(float(np.nextafter(observed[-1], np.inf)))

    def preference(cutoff):
        n = rates(rows, cutoff)
        clearance = min(abs(value - cutoff) for value in observed)
        return min(n["on"], n["off"]), n["on"] + n["off"], clearance, -cutoff

    best = max(candidates, key=preference)
    n = rates(rows, best)
    return {"cutoff": best if min(n["on"], n["off"]) / n["n"] >= MIN_RATE else None, "best_training": n}


def compare(records):
    folds = {}
    for train, hold in (FAMILIES, FAMILIES[::-1]):
        arms = {}
        for feature in FEATURES:
            calibration = calibrate(values(records[train], "png", feature))
            scored = {codec: rates(values(records[hold], codec, feature), calibration["cutoff"]) for codec in ENCODINGS}
            arms[feature] = {**calibration, "test": scored}
        detail, center = (arms[feature]["test"] for feature in FEATURES)
        joint = all(min(v["on"], v["off"], v["ordered"]) / v["n"] >= MIN_RATE for v in detail.values())
        differences = {codec: detail[codec]["on"] + detail[codec]["off"] - center[codec]["on"] - center[codec]["off"]
                       for codec in ENCODINGS}
        folds[hold] = {"trained_on": train, "arms": arms, "difference": differences,
                       "joint": joint, "beats_center": min(differences.values()) >= 0 and max(differences.values()) > 0}
    author_order = {codec: rates(values(records["mairi"], codec, "detail"), None)["ordered"] == 1
                    for codec in ENCODINGS}
    passed = all(v["joint"] and v["beats_center"] for v in folds.values()) and all(author_order.values())
    return {"folds": folds, "author_order": author_order, "passed": passed}


def check_formula():
    rng = np.random.default_rng(1729)
    blocks = rng.uniform(.1, .6, (1024, 4, 3))
    gain = np.array([1, 1, .908])
    first = summarize(blocks)
    second = summarize(blocks * gain)
    np.testing.assert_allclose(second["power"], np.array(first["power"]) * gain, rtol=1e-14, atol=1e-17)
    expected_shift = -np.log(gain[2])
    for name in FEATURES:
        np.testing.assert_allclose(second[name] - first[name], expected_shift, atol=1e-14)
    codes = np.arange(256, dtype=np.uint8)
    np.testing.assert_array_equal(encoded(linear(codes)), codes)
    flat = readout(np.full((80, 80, 3), 128, dtype=np.uint8))
    assert flat["detail"] is None and flat["center"] == 0 and flat["coverage"] == [1600, 1600]


def main():
    parser = ArgumentParser(description=__doc__)
    parser.add_argument("base", type=Path)
    parser.add_argument("report", type=Path)
    args = parser.parse_args()
    check_formula()
    records = read_states(args.base, enroll(args.base))
    recipes = {"clemons": "linear sRGB blue gain 0.907896471825135",
               "gros": "OpenStill golden-hour", "mairi": "author window-to-wall white balance"}
    result = {"environment": {"numpy": np.__version__, "pillow": pillow_version,
                              "libjpeg": Image.core.jpeglib_version},
              "recipes": recipes, "records": records, **compare(records)}
    with args.report.open("x", encoding="utf-8", newline="\n") as stream:
        json.dump(result, stream, indent=2, allow_nan=False)
        stream.write("\n")
    print(json.dumps({key: result[key] for key in ("folds", "author_order", "passed")}))


if __name__ == "__main__":
    main()
