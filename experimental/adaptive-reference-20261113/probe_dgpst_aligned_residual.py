"""Align two stored reconstructions before extracting their color difference."""

from argparse import ArgumentParser
from pathlib import Path
from time import monotonic

import cv2
import numpy as np
import torch

from probe_dgpst_self_calibrated_color import ARCHIVE, SELF_CASES, native_original, reference_for_score, render, scene_key
from probe_ordinary_local_response import (
    MANIFEST_SHA, PRESERVATION, admit, checked_json, checked_record, checked_rgb, inputs, json_to, panel, save,
)
from probe_signature_portrait_opposed_grades import passed_image
from score_dgpst_author_portrait import CASES, NEGATIVE, native_source, relative_grade
from segment import Segmenter


PREVIOUS = "dgpst-self-calibrated-color-20261206-c"
PREVIOUS_SHA = "d69bbada81aa911f8fe3144994e4f23554cf7458dedb19be674a401676d78c09"
PREVIOUS_SCORES = "cf56a2201467a64520db3a1944c6e3198b991ddf21cda7835e0a7bf64249df45"


def signal(image):
    light = cv2.cvtColor(image, cv2.COLOR_RGB2GRAY).astype(np.float32)
    mean = cv2.GaussianBlur(light, (0, 0), 5)
    square = cv2.GaussianBlur(light * light, (0, 0), 5)
    sigma = np.sqrt(np.maximum(square - mean * mean, 16))
    return np.rint((128 + 33 * (light - mean) / sigma).clip(0, 255)).astype(np.uint8)


def coordinates(image):
    h, w = image.shape[:2]
    x, y = np.meshgrid(np.arange(w, dtype=np.float32), np.arange(h, dtype=np.float32))
    return np.stack((x, y), axis=2)


def sample(pixels, xy):
    return cv2.remap(pixels, xy, None, cv2.INTER_LINEAR, borderMode=cv2.BORDER_REPLICATE)


def warp(target_signal, generated, xy):
    comparison = signal(generated)
    flow = cv2.DISOpticalFlow_create(cv2.DISOPTICAL_FLOW_PRESET_MEDIUM)
    toward = flow.calc(target_signal, comparison, None)
    backward = flow.calc(comparison, target_signal, None)
    where = xy + toward
    h, w = target_signal.shape
    in_bounds = ((where[..., 0] >= 0) & (where[..., 0] <= w - 1) &
                 (where[..., 1] >= 0) & (where[..., 1] <= h - 1))
    movement = np.linalg.norm(toward, axis=2)
    cycle = np.linalg.norm(toward + sample(backward, where), axis=2)
    mismatch = np.abs(sample(comparison, where).astype(np.int16) - target_signal)
    confidence = (np.clip(1 - cycle / 2, 0, 1) * np.clip((38 - mismatch) / 14, 0, 1)
                  * in_bounds * (movement <= 32))
    return sample(generated, where), confidence, toward


def register(original, crossed, same):
    if crossed.shape != same.shape:
        raise ValueError("Native raster sizes differ")
    target_signal = signal(native_original(original, crossed.shape))
    xy = coordinates(crossed)
    target_cross, q_cross, cross_movement = warp(target_signal, crossed, xy)
    target_same, q_same, self_movement = warp(target_signal, same, xy)
    common = np.minimum(q_cross, q_same)
    weight = common[..., None]
    aligned = [np.rint(raw * (1 - weight) + warped * weight).astype(np.uint8)
               for raw, warped in ((crossed, target_cross), (same, target_same))]
    output, rendering = render(original, *aligned)
    trusted = common >= .5
    summary = {**rendering, "high_confidence_fraction": float(trusted.mean()),
               "mean_weight": float(common.mean()),
               "cross_median_movement": float(np.median(np.linalg.norm(cross_movement, axis=2)[trusted])) if trusted.any() else None,
               "same_median_movement": float(np.median(np.linalg.norm(self_movement, axis=2)[trusted])) if trusted.any() else None}
    return output, summary


def shift_check(frame):
    h, w = frame.shape[:2]
    offset = np.array([8, -5], dtype=np.float32)
    transform = np.array([[1, 0, offset[0]], [0, 1, offset[1]]], dtype=np.float32)
    moved = cv2.warpAffine(frame, transform, (w, h), borderMode=cv2.BORDER_REFLECT_101)
    tinted = np.clip(moved.astype(np.int16) + [7, -3, 9], 0, 255).astype(np.uint8)
    _, confidence, found = warp(signal(frame), tinted, coordinates(frame))
    valid = confidence[32:-32, 32:-32] >= .5
    difference = np.linalg.norm(found[32:-32, 32:-32][valid] - offset, axis=1)
    if not len(difference) or valid.mean() < .25 or np.median(difference) > 1:
        raise ValueError("Synthetic geometry control failed")
    return {"tested_pixels": int(valid.size), "trusted_pixels": int(valid.sum()),
            "median_displacement_error": float(np.median(difference))}


def predict(base, archive, out, old, reverse):
    rows, checks = {}, {}
    for key, original, _, proof in inputs(base, sorted(CASES, reverse=reverse)):
        crossed, x_receipt = native_source(archive / CASES[key], proof["original"], proof["reference"])
        same, s_receipt = native_source(archive / SELF_CASES[scene_key(key)], proof["original"], proof["original"])
        if (x_receipt["native_sha256"], s_receipt["native_sha256"]) != (old[key]["cross_sha256"], old[key]["self_sha256"]):
            raise ValueError("Stored source identity does not match the prior experiment")
        label = scene_key(key)
        if label not in checks:
            exact, _ = register(original, same, same)
            np.testing.assert_array_equal(exact, original)
            reduced = native_original(original, crossed.shape)
            checks[label] = shift_check(reduced)
        result, stats = register(original, crossed, same)
        filename = key.replace("/", "-")
        rows[key] = {"png": save(out / f"{filename}.png", result), "original": proof["original"], "flow": stats}
    return rows, checks


def evaluate(base, folder, out, predictions, previous, scores):
    gallery = base / "sage-gallery-source-20261205"
    manifest = {row["file"]: row["sha256"] for row in checked_json(gallery / "manifest.json", MANIFEST_SHA)}
    repid = checked_record(base, "repid_report")["pairs"]
    segmenter = Segmenter()
    results, tiles = {}, {}
    try:
        for key, estimate in sorted(predictions.items()):
            prior = previous[key]
            original = checked_rgb(folder / key / "original.png", prior["original"])
            methods = {"13": checked_rgb(folder / key / "13.png", prior["outputs"]["13"]),
                       "same-coordinate": checked_rgb(folder / key / "self_subtracted.png", prior["outputs"]["self_subtracted"]),
                       "registered": checked_rgb(out / f"{key.replace('/', '-')}.png", estimate["png"])}
            group, subject = key.split("/", 1)
            masks, wanted = reference_for_score(base, gallery, manifest, repid, segmenter, group, subject, original)
            metrics = {name: relative_grade(image, original, wanted, masks, group == "gallery")
                       for name, image in methods.items()}
            if metrics["same-coordinate"] != scores["cases"][key]["scores"]["self_subtracted"]:
                raise ValueError("Failed to reproduce prior sampling control")
            alignment = {name: admit(original, img)[1] for name, img in methods.items()}
            existing, scored = (metrics[name]["regions"] for name in ("13", "registered"))
            lost = [zone for zone, value in existing.items() if passed_image({zone: value})
                    and not passed_image({zone: scored[zone]})]
            regressed = {zone: scored[zone]["mae"] - existing[zone]["mae"] for zone in sorted(PRESERVATION & existing.keys())
                         if existing[zone]["available"] and scored[zone]["mae"] - existing[zone]["mae"] >= 1}
            results[key] = {"joint": {name: alignment[name] and metrics[name]["joint"] for name in methods},
                            "structure": alignment, "metrics": metrics, "lost": lost, "regressed": regressed}
            tiles[key] = {"original": original, **methods, "desired": wanted}
    finally:
        segmenter.close()
    return results, panel(out / "compare.png", tiles)


def run(base, out, reverse):
    start = monotonic()
    torch.set_num_threads(4)
    cv2.setNumThreads(1)
    folder = base / PREVIOUS
    old = checked_json(folder / "predictions.json", PREVIOUS_SHA)["cases"]
    previous_scores = checked_json(folder / "results.json", PREVIOUS_SCORES)
    out.mkdir()
    renders, checks = predict(base, base / ARCHIVE, out, old, reverse)
    json_to(out / "predictions.json", {"cases": renders, "shift_controls": checks})
    results, board = evaluate(base, folder, out, renders, old, previous_scores)
    newly_passing = [key for key, row in results.items() if row["joint"]["registered"]
                     and not any(row["joint"][name] for name in ("13", "same-coordinate"))]
    eligible = (len(newly_passing) >= 2 and any(key.startswith("repid/") and key not in NEGATIVE for key in newly_passing)
                and not any(row["lost"] or row["regressed"] for row in results.values())
                and all(results[key]["joint"]["registered"] for key in NEGATIVE))
    json_to(out / "evidence.json", {"cases": results, "advance": eligible, "new_passing": newly_passing,
                                   "old_receipt_sha256": PREVIOUS_SHA, "board_sha256": board})
    print(f"Advance={eligible}, {len(newly_passing)} new cases, {monotonic() - start:.2f} seconds", flush=True)


if __name__ == "__main__":
    parser = ArgumentParser(description=__doc__)
    parser.add_argument("base", type=Path)
    parser.add_argument("output", type=Path)
    parser.add_argument("--reverse", action="store_true")
    args = parser.parse_args()
    run(args.base, args.output, args.reverse)
