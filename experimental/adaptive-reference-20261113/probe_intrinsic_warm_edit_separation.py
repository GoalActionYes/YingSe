"""Read a fixed albedo-versus-shading score on already matched warm references."""

from argparse import ArgumentParser
import json
from pathlib import Path
from time import monotonic

import numpy as np
from PIL import Image, ImageDraw

from probe_fau_estimated_light import predictor
from probe_intrinsic_prior import digest, to_linear, to_srgb


GROUPS = ("mit", "gros")
ENCODINGS = ("png", "jpeg")
STATES = ("base-off", "base-on", "captured-off", "captured-on")
METHODS = ("rgb", "albedo_minus_light")
SOURCE_HASH = "023beb1e8273565b1c6e26808badcbb40abdde93358a6de78a40593114bce252"
LIMIT_SECONDS = 120
MIN_CALIBRATION_GAP = .02


def read_reference(root, manifest, group, extension, state):
    path = root / "inputs" / group / extension / f"{state}.{extension}"
    expected = manifest[group][extension][state]["input"]
    if digest(path) != expected:
        raise ValueError(f"Reference hash changed: {path}")
    with Image.open(path) as image:
        if image.mode != "RGB":
            raise ValueError(f"Expected RGB: {path}")
        image.thumbnail((256, 256), Image.Resampling.BILINEAR)
        return np.array(image), expected


def log_rb(array):
    return np.log(array[..., 0]) - np.log(array[..., 2])


def describe(image, prediction):
    normal = ((image >= 16) & (image <= 239)).all(axis=-1)
    a, s, _ = prediction
    floors = (a[..., (0, 2)] > 1e-4).all(axis=-1) & (s[..., (0, 2)] > 1e-4).all(axis=-1)
    valid = normal & floors
    rgb_count, intrinsic_count = int(normal.sum()), int(valid.sum())
    coverage = intrinsic_count / rgb_count if rgb_count else 0.
    values = {method: None for method in METHODS}
    if rgb_count >= 256:
        values["rgb"] = float(np.median(log_rb(to_linear(image[normal] / 255.))))
    if intrinsic_count >= 256 and coverage >= .5:
        values["albedo_minus_light"] = float(np.median(log_rb(a[valid]) - log_rb(s[valid])))
    return {"scores": values, "rgb_pixels": rgb_count,
            "intrinsic_pixels": intrinsic_count, "coverage": coverage}


def calibrate(data, method):
    scores = [data[state]["scores"][method] for state in STATES]
    if any(value is None for value in scores):
        return {"gap": None, "threshold": None}
    high_off = max(value for state, value in zip(STATES, scores, strict=True) if state.endswith("-off"))
    low_on = min(value for state, value in zip(STATES, scores, strict=True) if state.endswith("-on"))
    gap = low_on - high_off
    return {"gap": gap, "threshold": (high_off + low_on) / 2 if gap >= MIN_CALIBRATION_GAP else None}


def classify(records):
    result = {}
    for method in METHODS:
        results = {}
        for held, other in ((GROUPS[0], GROUPS[1]), (GROUPS[1], GROUPS[0])):
            calibration = calibrate(records[other]["png"], method)
            threshold = calibration["threshold"]
            predictions = {}
            for extension in ENCODINGS:
                rows = {}
                for state, row in records[held][extension].items():
                    score = row["scores"][method]
                    predicted = None if score is None or threshold is None else score >= threshold
                    expected = state.endswith("-on")
                    rows[state] = {"expected": expected, "predicted": predicted,
                                   "correct": predicted is not None and predicted == expected}
                predictions[extension] = rows
            results[held] = {**calibration, "predictions": predictions}
        correct = sum(row["correct"] for trial in results.values()
                      for encoding in trial["predictions"].values() for row in encoding.values())
        covered = sum(row["predicted"] is not None for trial in results.values()
                      for encoding in trial["predictions"].values() for row in encoding.values())
        result[method] = {"held": results, "correct": correct, "covered": covered}
    return result


def make_panel(path, tiles):
    col, row = 260, 286
    panel = Image.new("RGB", (3 * col, 4 * row), "#202020")
    pen = ImageDraw.Draw(panel)
    for r, (state, image, prediction) in enumerate(tiles):
        layers = (image, *(np.rint(to_srgb(x) * 255).astype(np.uint8) for x in prediction[:2]))
        for c, (name, pixels) in enumerate(zip(("Input", "Albedo estimate", "Light estimate"), layers, strict=True)):
            x, y = c * col, r * row
            pen.text((x + 6, y + 5), f"{state} / {name}", fill="white")
            py, px = pixels.shape[:2]
            panel.paste(Image.fromarray(pixels), (x + (col - px) // 2, y + 24 + (256 - py) // 2))
    panel.save(path)


def run(root, out):
    start = monotonic()
    source = root / "inputs.json"
    if digest(source) != SOURCE_HASH:
        raise ValueError("Source receipt no longer matches")
    manifest = json.loads(source.read_text(encoding="utf-8"))
    estimate = predictor()
    out.mkdir()
    records = {}
    for group in GROUPS:
        folder = out / group
        folder.mkdir()
        group_records, tiles = {}, []
        for extension in ENCODINGS:
            rows = {}
            for state in STATES:
                image, input_hash = read_reference(root, manifest, group, extension, state)
                values = estimate(image)
                data = folder / f"{extension}-{state}.npz"
                np.savez(data, image=image, prediction=values)
                rows[state] = {**describe(image, values), "input_sha256": input_hash,
                               "array_sha256": digest(data), "shape": list(image.shape)}
                if extension == "png":
                    tiles.append((state, image, values))
                if monotonic() - start > LIMIT_SECONDS:
                    raise TimeoutError("Stopped at the fixed inference time budget")
            group_records[extension] = rows
        make_panel(folder / "layers.png", tiles)
        records[group] = group_records
        print(f"Saved four PNG and four JPEG reference estimates for {group}", flush=True)
    comparison = classify(records)
    report = {"source": SOURCE_HASH, "records": records, "classification": comparison,
              "passed": comparison["albedo_minus_light"]["correct"] == 16
              and comparison["rgb"]["correct"] < 16}
    (out / "report.json").write_text(json.dumps(report, indent=2, allow_nan=False) + "\n", encoding="utf-8")


if __name__ == "__main__":
    parser = ArgumentParser(description=__doc__)
    parser.add_argument("source", type=Path)
    parser.add_argument("output", type=Path)
    args = parser.parse_args()
    run(args.source, args.output)
