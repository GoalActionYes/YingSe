"""Test a uniform geometric explanation and bound errors under local coordinate uncertainty."""

from argparse import ArgumentParser
from itertools import product
import json
from pathlib import Path
from time import monotonic

import cv2
import numpy as np
from PIL import Image

from probe_synclight_cross_view import detect
from probe_target_mirror_chroma import checked_json, checked_rgb, digest
from probe_warmth_development_workbench import read_export
from spatial_render import finish_spatial


RESULT_SHA = "0708927a02e60b17adb45e896f0dc7d1270c45bf4e1fe8348c4d451b0b48773a"
EXPORT_SHA = "16bd8c68b7a9c6536e93c935daa79e3a18ece3c01f752a0c18758b4c3ee8efaa"
PROTOCOL = Path(__file__).with_name("photonica-local-alignment-bound-protocol.md")
RADIUS = 4
SCENES = ("backlight", "daylight", "greens", "night")
PRESETS = ("everyday", "road-trip")
MASK_SHA = {
    "backlight-bright_neutral": "af2d6de41724394a8618944bc7e84cb1b5a69d3493c67eeed8076e8b98e05923",
    "backlight-face_skin": "9965a2fc24ed18bb7f42f2f6be532944d292835d1c54a4b0a13ab1b7dfb59355",
    "daylight-bright_neutral": "84cd2eeffbc1ab36420526bda762dc063966dc7f3685f4be8b31fc8f8d6dc90f",
    "daylight-face_skin": "d2ff27cc1d145c927e7ef229328a4ea04d7f3c565d8a3a81d8846522a63a62af",
    "greens-bright_neutral": "742a205427215f1a4d6cda3ce64174494f225435a52fce0376d99815153a32d5",
    "night-bright_neutral": "ed6d1ceff345e4b5f7d00e3137b319ea8022413d9fcccc97d087ce0652d3526e",
}
WHOLE_SHA = "ab59af453d4163e2a3b1088a4446cb18964e538879a8f08df4149f0aeb9e46a1"


def match(sift, original, edited):
    source_points, first = detect(sift, original)
    target_points, second = detect(sift, edited)
    if min(len(source_points), len(target_points)) < 2:
        return np.empty((0, 2), np.float32), np.empty((0, 2), np.float32)
    matcher = cv2.BFMatcher()

    def candidates(a, b):
        return {best.queryIdx: best.trainIdx for best, other in matcher.knnMatch(a, b, k=2)
                if best.distance < .75 * other.distance}

    forward, backward = candidates(first, second), candidates(second, first)
    pairs = [(x, y) for x, y in forward.items() if backward.get(y) == x]
    return tuple(np.float32([points[pair[slot]].pt for pair in pairs]).reshape(-1, 2)
                 for slot, points in enumerate((source_points, target_points)))


def positions(source, affine):
    return source @ affine[:, :2].T + affine[:, 2]


def geometry(sift, original, edited):
    source, destination = match(sift, original, edited)
    h, w = original.shape[:2]
    corners = np.array([[0, 0], [w-1, 0], [0, h-1], [w-1, h-1]], dtype=np.float64)
    parity = np.floor(source / 64).sum(axis=1).astype(int) % 2
    quadrants = (source[:, 0] >= w/2) + 2*(source[:, 1] >= h/2)
    result = {}
    for fold in (0, 1):
        fit = parity == fold
        status = {"train": int(fit.sum()), "test": int((~fit).sum()), "explains": False}
        result[str(fold)] = status
        if min(status["train"], status["test"]) < 24 or len(np.unique(quadrants[~fit])) < 3:
            continue
        cv2.setRNGSeed(20261204)
        affine, inliers = cv2.estimateAffinePartial2D(source[fit], destination[fit], method=cv2.RANSAC,
                                                     ransacReprojThreshold=1.)
        if affine is None or int(inliers.sum()) < 24:
            continue
        uncorrected = np.linalg.norm(destination[~fit] - source[~fit], axis=1)
        corrected = np.linalg.norm(destination[~fit] - positions(source[~fit], affine), axis=1)
        before, after = (float(np.percentile(reading, 90)) for reading in (uncorrected, corrected))
        displacement = float(np.linalg.norm(positions(corners, affine) - corners, axis=1).max())
        status.update(before_p90=before, after_p90=after, max_corner_px=displacement, affine=affine.tolist(),
                      inliers=int(inliers.sum()), explains=displacement <= 4 and after <= 1 and before-after >= .25)
    return {"matches": len(source), "explained": all(row["explains"] for row in result.values()), "folds": result}


def intervals(original, edited):
    kernel = np.ones((2*RADIUS+1, 2*RADIUS+1), np.uint8)
    extrema = (cv2.erode(edited, kernel), cv2.dilate(edited, kernel))
    return (np.floor((original.astype(np.int16) + 4*extrema[0].astype(np.int16)) / 5).astype(np.int16),
            np.ceil((original.astype(np.int16) + 4*extrema[1].astype(np.int16)) / 5).astype(np.int16))


def box_distance(pixels, low, high):
    return np.maximum(low - pixels, 0) + np.maximum(pixels - high, 0)


def bounds(original, off, on, edges, mask):
    low, high = (edge[mask] for edge in edges)
    target, off, on = (image[mask].astype(np.int16) for image in (original, off, on))
    delta = on - off
    low_edit, high_edit = low - target, high - target
    upper = np.where(delta >= 0, high_edit, low_edit)
    max_dot = int(np.multiply(upper, delta, dtype=np.int64).sum())
    return {"off_mae": float(np.abs(off-target).mean()),
            "on_mae_lower": float(box_distance(on, low, high).mean()),
            "response_mae_lower": float(box_distance(delta, low_edit, high_edit).mean()),
            "response_dot_upper": max_dot, "negative_response_robust": max_dot < 0}


def frame(root, report, scene, style):
    path = root / "inputs" / f"{scene}-{style}.png"
    return checked_rgb(path, report["source_files"][scene][style]["normalized_png"])


def controls(sift, photos):
    source = photos["greens"]["original"]
    h, w = source.shape[:2]
    tone = np.rint(255*(np.arange(256)/255.)**.83).astype(np.uint8)
    known = np.array([[1.0015, 0, 1.6], [0, 1.0015, -1.]])
    altered = cv2.warpAffine(tone[source], known, (w, h), borderMode=cv2.BORDER_REFLECT_101)
    same = geometry(sift, source, tone[source])
    moved = geometry(sift, source, altered)
    assert not same["explained"] and moved["explained"]
    corners = np.float64([[0, 0], [w-1, 0], [0, h-1], [w-1, h-1]])
    residuals = [float(np.linalg.norm(positions(corners, np.array(row["affine"])) - positions(corners, known),
                                      axis=1).max()) for row in moved["folds"].values()]
    assert max(residuals) <= .35
    mismatches = [geometry(sift, photos[first]["original"], photos[second]["original"])
                  for first, second in (("daylight", "backlight"), ("greens", "night"))]
    assert not any(item["explained"] for item in mismatches)
    rng = np.random.default_rng(20261204)
    original, edited, off, on = (rng.integers(0, 256, size=(13, 15, 3), dtype=np.uint8) for _ in range(4))
    result = bounds(original, off, on, intervals(original, edited), np.ones(original.shape[:2], bool))
    delta = np.subtract(on, off, dtype=np.int16)
    ys, xs = np.indices(original.shape[:2])
    for dy, dx in product(range(-RADIUS, RADIUS+1), repeat=2):
        displaced = edited[np.clip(ys+dy, 0, 12), np.clip(xs+dx, 0, 14)]
        expected = finish_spatial(original, displaced, .8)
        edit = np.subtract(expected, original, dtype=np.int16)
        assert result["on_mae_lower"] <= np.abs(np.subtract(on, expected, dtype=np.int16)).mean()
        assert result["response_mae_lower"] <= np.abs(delta-edit).mean()
        assert result["response_dot_upper"] >= np.multiply(delta, edit, dtype=np.int64).sum()
    return {"same_grade_only": same, "known_warp": moved, "corner_error_px": residuals,
            "different_content": mismatches, "enumerated_integer_translations": (2*RADIUS+1)**2}


def score(root, report, receipt, photos, reverse):
    regions, profiles, result = {}, {}, {}
    for scene in SCENES:
        needed = ("whole", "bright_neutral", "face_skin") if scene in SCENES[:2] else ("whole", "bright_neutral")
        regions[scene] = {}
        for label in needed:
            key = f"{scene}-{label}"
            path = root / "regions" / f"{key}.png"
            expected_hash = WHOLE_SHA if label == "whole" else MASK_SHA[key]
            if digest(path) != expected_hash:
                raise ValueError(f"Changed development region: {key}")
            with Image.open(path) as image:
                regions[scene][label] = np.asarray(image, dtype=bool)
        profiles[scene] = {preset: intervals(photos[scene]["original"], photos[scene][preset]) for preset in PRESETS}
    for name in sorted(report["groups"], reverse=reverse):
        target = name.split("-from-")[0]
        original = photos[target]["original"]
        result[name] = {}
        for style in sorted(report["groups"][name]["presets"]):
            result[name][style] = {}
            saved = {}
            for engine in ("1.3", "13"):
                rows = receipt[engine]["outputs"][name]
                saved[engine] = [read_export(root / engine / "cases" / name / f"{role}.png",
                                             rows[role]["output"], original.shape) for role in ("original", style)]
            saved["half"] = [finish_spatial(original, frame, .5) for frame in saved["13"]]
            for engine, (off, on) in saved.items():
                original_metrics = report["groups"][name]["presets"][style][engine]["areas"]
                statistics = {}
                for label, mask in regions[target].items():
                    old = original_metrics[label]
                    assert old["pixels"] == int(mask.sum())
                    if not old["available"]:
                        continue
                    row = bounds(original, off, on, profiles[target][style], mask)
                    assert abs(old["off_matches_original_mae"] - row["off_mae"]) <= 1e-12
                    assert row["on_mae_lower"] <= old["on_matches_authored_mae"] + 1e-12
                    assert row["response_mae_lower"] <= old["response_mae"] + 1e-12
                    statistics[label] = row
                result[name][style][engine] = statistics
    return result


def run(root, out, reverse):
    started = monotonic()
    cv2.setNumThreads(1)
    sift = cv2.SIFT_create(nfeatures=3000)
    report = checked_json(root / "results.json", RESULT_SHA)
    receipt = checked_json(root / "exports.json", EXPORT_SHA)
    photos = {name: {style: frame(root, report, name, style) for style in ("original", *PRESETS)} for name in SCENES}
    validation = controls(sift, photos)
    local = {scene: {preset: geometry(sift, photos[scene]["original"], photos[scene][preset]) for preset in PRESETS}
             for scene in sorted(SCENES, reverse=reverse)}
    readouts = score(root, report, receipt, photos, reverse)
    payload = {"geometric_fit": local, "controls": validation, "readouts": readouts,
               "radius": RADIUS, "driver": digest(Path(__file__)), "protocol": digest(PROTOCOL),
               "input_results_sha256": RESULT_SHA, "input_exports_sha256": EXPORT_SHA}
    with out.open("x", encoding="utf-8", newline="\n") as file:
        json.dump(payload, file, indent=2, sort_keys=True, allow_nan=False)
        file.write("\n")
    elapsed = monotonic() - started
    if elapsed > 90:
        raise TimeoutError(f"Exceeded diagnostic budget ({elapsed:.2f} seconds)")
    print(f"Wrote {len(readouts)} direction records in {elapsed:.2f} seconds", flush=True)


if __name__ == "__main__":
    cli = ArgumentParser(description=__doc__)
    cli.add_argument("root", type=Path)
    cli.add_argument("out", type=Path)
    cli.add_argument("--reverse", action="store_true")
    args = cli.parse_args()
    run(args.root, args.out, args.reverse)
