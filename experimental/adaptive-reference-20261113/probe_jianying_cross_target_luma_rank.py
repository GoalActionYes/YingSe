"""Test whether the same native reference grade transfers across two targets."""

from argparse import ArgumentParser
from hashlib import sha256
import json
from pathlib import Path
from time import monotonic

import cv2
import numpy as np
from PIL import Image
from scipy.spatial import cKDTree

from probe_jianying_heldout_mapping import preview_files, score, to_rgb8, training_masks
from probe_jianying_portrait_strength import REGIONS


PROFILES = {
    "first": ("jianying-native-cross-scene-20261207", "2026-12-07-jianying-cross-scene-preview-evidence.json"),
    "gros": ("jianying-gros-second-target-20261207", "2026-12-07-jianying-gros-second-target-inputs.json"),
}
REFERENCES = ("reference-light-only.png", "reference-light-and-warm-look.png")
LUMA = np.array([.2126, .7152, .0722])
PERCENTILES = np.arange(1, 100) / 100.
BUDGET_SECONDS = 120


def colors(rgb):
    y = rgb @ LUMA
    return np.stack((y, rgb[..., 0] - y, rgb[..., 2] - y), axis=-1)


def align_luminance(source, target):
    first = np.quantile(source, PERCENTILES)
    second = np.quantile(target[8:-8, 8:-8], PERCENTILES)
    knots, inverse, counts = np.unique(second, return_inverse=True, return_counts=True)
    if len(knots) < 2:
        return target.copy()
    values = np.bincount(inverse, weights=first) / counts
    return np.interp(target, knots, values)


def trained_lookup(source, target):
    distance, hits = cKDTree(source).query(target.reshape(-1, 3), k=24, workers=2)
    kernel = np.exp(-(distance**2 - distance[:, :1]**2) / (2 * 4.**2))
    weights = kernel / kernel.sum(axis=1, keepdims=True)
    return hits, weights, distance[:, 0].reshape(target.shape[:2]) <= 4


def lookup_delta(hits, weights, residual, target):
    estimates = np.einsum("pk,pkc->pc", weights, residual[hits]).reshape(target.shape)
    return to_rgb8(target + estimates)


def controls():
    source = np.broadcast_to(np.linspace(40, 140, 240)[None, :, None], (80, 240, 3)).copy()
    alternate = source + 60.
    training = colors(source)[9:-8:3, 9:-8:3].reshape(-1, 3)
    flat = np.zeros_like(training)
    known = flat + (4., -3., 7.)
    shifted = colors(alternate)
    shifted[..., 0] = align_luminance(training[:, 0], shifted[..., 0])
    corrected = trained_lookup(training, shifted)[:2]
    np.testing.assert_array_equal(lookup_delta(*corrected, flat, alternate), to_rgb8(alternate))
    np.testing.assert_array_equal(lookup_delta(*corrected, known, alternate), to_rgb8(alternate + [4., -3., 7.]))
    response = np.repeat(((training[:, 0] - 90) * .30)[:, None], 3, axis=1)
    absolute = trained_lookup(training, colors(alternate))[:2]
    fixed = lookup_delta(*absolute, response, alternate)
    positioned = lookup_delta(*corrected, response, alternate)
    want = to_rgb8(alternate + (source - 90.) * .30)
    core = np.s_[12:-12, 28:-28]
    errors = [float(np.abs(test[core].astype(float) - want[core]).mean()) for test in (fixed, positioned)]
    if errors[0] - errors[1] < 4. or errors[1] > 1.:
        raise AssertionError(f"Relative luminance control must favor the rank coordinate: {errors}")
    return dict(zip(("fixed", "relative"), errors))


def input_profile(base, reports, name):
    folder, manifest = PROFILES[name]
    payload = (reports / manifest).read_bytes()
    documented = json.loads(payload)
    native = documented["jianying"]
    if native["build"] != "11.9.3.14954" or native["preview_slider_display"] != 80:
        raise ValueError("Expected matching native version and control setting.")
    ref_hashes = {ref: documented["inputs_sha256"][ref] for ref in REFERENCES}
    for ref, value in ref_hashes.items():
        if sha256((base / folder / ref).read_bytes()).hexdigest() != value:
            raise ValueError(f"Unexpected reference: {ref}")
    regions = documented.get("measurement_regions", REGIONS)
    views, calibration = preview_files(base / folder, documented, regions)
    stats = {label: cv2.blur(pixels.astype(float), (5, 5)) for label, pixels in views.items()}
    return stats, regions, calibration, sha256(payload).hexdigest(), ref_hashes


def transfer(source, target, regions, output, label, reverse):
    """Predict both frames before obtaining any target preview scores."""
    source_off, target_off = source["off"], target["off"]
    color_base = colors(source_off)[9:-8:3, 9:-8:3].reshape(-1, 3)
    original = colors(target_off)
    adjusted = original.copy()
    adjusted[..., 0] = align_luminance(color_base[:, 0], original[..., 0])
    maps = {name: trained_lookup(color_base, feature) for name, feature in
            (("fixed", original), ("relative", adjusted))}
    _, masks = training_masks(target_off.shape[:2], regions)
    passed_predictions = {}
    # No graded target fields are passed to the source predictor.
    for role in sorted(("cyan", "warm"), reverse=reverse):
        correction = (source[role] - source_off)[9:-8:3, 9:-8:3].reshape(-1, 3)
        passed_predictions[role] = {
            "off": to_rgb8(target_off),
            **{mode: lookup_delta(hits, weights, correction, target_off)
               for mode, (hits, weights, _) in maps.items()}
        }
        for mode, prediction in passed_predictions[role].items():
            Image.fromarray(prediction).save(output / f"{label}-{role}-{mode}.png")
    return passed_predictions, masks, {mode: entry[2] for mode, entry in maps.items()}


def evaluate(target, predictions, masks, support, output, label):
    truth = {role: to_rgb8(target[role]) for role in ("cyan", "warm")}
    rows, boards = {}, {}
    for role, known in truth.items():
        Image.fromarray(known).save(output / f"{label}-{role}-native.png")
        frames = predictions[role]
        rows[role] = {
            region: {mode: score(frame, known, mask, support.get(mode, np.ones(mask.shape, dtype=bool)))
                     for mode, frame in frames.items()}
            for region, mask in masks.items()
        }
        boards[f"{label} / {role}"] = {"native": known, **frames}
    residual = ((truth["warm"].astype(float) - truth["cyan"]) @ np.array([1., 0., -1.]))
    switch = {}
    for mode in ("off", "fixed", "relative"):
        delta = ((predictions["warm"][mode].astype(float) - predictions["cyan"][mode]) @ np.array([1., 0., -1.]))
        switch[mode] = {name: float((delta - residual)[mask].mean()) for name, mask in masks.items()}
    return {"zones": rows, "warm_switch_error": switch}, boards


def meets_limits(row, mode):
    return (all(value[mode]["mae"] <= 3 and abs(value[mode]["red_minus_blue_error"]) <= 2 and
                value[mode]["support"] >= .70
                for state in row["zones"].values() for value in state.values()) and
            all(abs(value) <= 2 for value in row["warm_switch_error"][mode].values()))


def worst(row, mode):
    return max(value[mode]["mae"] for role in row["zones"].values() for value in role.values())


def run(base, reports, output, reverse):
    from probe_target_mirror_chroma import panel

    started = monotonic()
    cv2.setNumThreads(1)
    synthetic = controls()
    names = sorted(PROFILES, reverse=reverse)
    inputs = {name: input_profile(base, reports, name) for name in names}
    if inputs[names[0]][-1] != inputs[names[1]][-1]:
        raise ValueError("The source and target references must match.")
    output.mkdir()
    rows, boards = {}, {}
    for src, dst in zip(names, reversed(names), strict=True):
        target, regions = inputs[dst][:2]
        label = f"{src}-to-{dst}"
        output_rgb, masks, support = transfer(inputs[src][0], {"off": target["off"]}, regions, output, label, reverse)
        rows[label], views = evaluate(target, output_rgb, masks, support, output, label)
        boards.update(views)
    fixed = all(meets_limits(row, "fixed") for row in rows.values())
    relative = all(meets_limits(row, "relative") and worst(row, "fixed") - worst(row, "relative") >= .5
                   for row in rows.values())
    panel(output / "compare.png", dict(sorted(boards.items())))
    evidence = {"inputs": {name: {"calibration": contents[2], "manifest": contents[3]}
                           for name, contents in inputs.items()},
                "directional_results": rows, "fixed_pass": fixed, "relative_pass": relative, "synthetic": synthetic,
                "hashes": {item.name: sha256(item.read_bytes()).hexdigest() for item in sorted(output.glob("*.png"))}}
    (output / "evidence.json").write_text(json.dumps(evidence, indent=2, sort_keys=True, allow_nan=False) + "\n",
                                          encoding="utf-8")
    elapsed = monotonic() - started
    print(f"Fixed={fixed} relative={relative} in {elapsed:.2f}s", flush=True)
    if elapsed > BUDGET_SECONDS:
        raise TimeoutError("The fixed comparison exceeded its CPU budget.")


if __name__ == "__main__":
    parser = ArgumentParser(description=__doc__)
    for argument in ("base", "reports", "output"):
        parser.add_argument(argument, type=Path)
    parser.add_argument("--reverse", action="store_true")
    run(**vars(parser.parse_args()))
