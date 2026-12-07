"""Calibrate native preview and bypass MP4 geometry before the shared CUBE fit."""
from argparse import ArgumentParser
import json
from pathlib import Path
from time import monotonic

import numpy as np
from PIL import Image
from scipy.ndimage import gaussian_filter, map_coordinates, sobel
from scipy.optimize import least_squares
from scipy.spatial import cKDTree

from probe_jianying_full_frame_cube import (
    GRADES, block_masks, collect_metrics, export_cube, external, fit, render,
)
from probe_jianying_shared_cube_bound import PROFILES, observations
from probe_target_mirror_chroma import digest, panel, save


PROTOCOL = Path(__file__).with_name("jianying-bypass-geometry-protocol.md")
PREVIOUS = "ff63d8c4ab67e230cdc5a49ed7d50f875d2d123d499bcf942d0934a91ebcefe3"
LUMA = np.array((.2126, .7152, .0722))


def coordinates(shape):
    y, x = np.indices(shape, dtype=np.float64)
    norm_x = 2 * x / (shape[1] - 1) - 1
    norm_y = 2 * y / (shape[0] - 1) - 1
    return y, x, norm_y, norm_x


def warped_grid(params, grid):
    dx, dy, sx, sy = params
    y, x, ny, nx = grid
    return np.stack((y + dy + sy * ny, x + dx + sx * nx))


def warp(source, params):
    loc = warped_grid(params, coordinates(source.shape[:2]))
    sampled = [map_coordinates(source[..., i].astype(float), loc, order=1, mode="nearest") for i in range(3)]
    return np.rint(np.stack(sampled, axis=-1)).astype(np.uint8)


def highpass(luma):
    return gaussian_filter(luma, .7) - gaussian_filter(luma, 3.)


def fit_geometry(moving, target, mask):
    src = highpass(moving @ LUMA)
    dst = highpass(target @ LUMA)[mask]
    grid = tuple(a[mask] for a in coordinates(mask.shape))
    zeros = np.zeros(4)
    fit = least_squares(
        lambda params: map_coordinates(src, warped_grid(params, grid), order=1, mode="nearest") - dst,
        zeros, method="trf", diff_step=.001, bounds=(-3., 3.), loss="soft_l1", f_scale=1.,
        max_nfev=50,
    )
    if not fit.success or not np.isfinite(fit.x).all():
        raise ValueError(f"Could not recover geometry: {fit.message}")
    return fit.x


def controls():
    yy, xx = np.indices((140, 210), dtype=float)
    pattern = 119 + 23*np.cos(xx/11. + yy/21.) + 15*np.sin(xx/4. - yy/6.) + 21*np.cos(yy/9.)
    pattern += 10*np.sin(xx/7. + yy/18.)
    frame = np.rint(np.stack((pattern + 15, pattern, pattern - 7), axis=-1)).astype(np.uint8)
    margin = np.zeros(frame.shape[:2], dtype=bool)
    margin[8:-8, 8:-8] = True
    learning, _, _ = block_masks(margin)
    default = fit_geometry(frame, frame, learning)
    np.testing.assert_array_equal(warp(frame, default), frame)
    known = np.array((.85, -.70, .50, -.40))
    actual = fit_geometry(frame, warp(frame, known), learning)
    np.testing.assert_allclose(actual, known, atol=.23)
    return {"identity": default.tolist(), "known": known.tolist(), "recovered": actual.tolist()}


def bypass_metrics(moving, target, holdout, groups):
    delta = np.abs(moving.astype(np.int16) - target).mean(axis=2)
    luma = target @ LUMA
    contrast = np.hypot(sobel(luma, axis=0), sobel(luma, axis=1))
    top = holdout & (contrast >= np.percentile(contrast[holdout], 80))
    by_tile = {str(i): float(delta[holdout & (groups == i)].mean()) for i in np.unique(groups[holdout])
               if (holdout & (groups == i)).sum() >= 256}
    return {"rgb_mae": float(delta[holdout].mean()), "edge_mae": float(delta[top].mean()),
            "max_tile_mae": max(by_tile.values()), "tiles": by_tile}


def confirm_prior(folder, data, key, original):
    leaf = f"warm-mp4_off-{key}-source.png"
    raw_path = folder / leaf
    if digest(raw_path) != data["png_sha256"][leaf]:
        raise ValueError("The frozen bypass MP4 source image changed")
    with Image.open(raw_path) as before:
        np.testing.assert_array_equal(np.asarray(before.convert("RGB")), original)


def grade(out, states, premade, raw, evidence, by_case, reverse):
    ordered = sorted(states)
    if reverse:
        ordered.reverse()
    pool = np.concatenate([premade[key][by_case[key][0]] for key in sorted(states)])
    primary = {}
    for role in reversed(GRADES) if reverse else GRADES:
        target = {key: states[key][1][role] for key in ordered}
        labels = np.concatenate([target[key][by_case[key][0]] for key in sorted(states)])
        cube = fit(pool, labels)
        path = out / f"{role}-geometry.cube"
        export_cube(path, cube)
        prior = raw["results"][f"{role}/mp4_off"]["shots"]
        scores, boards = {}, {}
        for key in ordered:
            before, holdout, groups = by_case[key]
            input_path = out / f"{key}-geometry.png"
            predicted = render(cube, premade[key])
            decoded = external(out, path, input_path)
            diff = np.abs(predicted.astype(np.int16) - decoded)
            coverage, _ = cKDTree(np.unique(pool, axis=0)).query(premade[key].reshape(-1, 3), k=1, workers=2)
            evaluated = collect_metrics(predicted, target[key], (coverage <= 4).reshape(holdout.shape),
                                        holdout, groups, states[key][2])
            scores[key] = {"adjusted": evaluated,
                           "original": {label: prior[key]["shared"][label] for label in ("holdout", "zones", "passes")},
                           "training_pixels": int(before.sum()), "external_max": int(diff.max())}
            save(out / f"{key}-{role}-geometry-render.png", predicted)
            save(out / f"{key}-{role}-external.png", decoded)
            boards[key] = {"native target": target[key], "baseline": evidence[key][role],
                           "after frame alignment": predicted}
        panel(out / f"{role}-comparison.png", {key: boards[key] for key in sorted(boards)})
        primary[role] = {"cube_sha256": digest(path), "cases": scores}
    return primary


def run(base, docs, prior, out, reverse):
    start = monotonic()
    control = controls()
    receipt = prior / "results.json"
    if digest(receipt) != PREVIOUS:
        raise ValueError("Unexpected parent comparison")
    original = json.loads(receipt.read_bytes())
    order = sorted(PROFILES, reverse=reverse)
    states = {key: observations(base, docs, key) for key in order}
    out.mkdir()
    baseline, aligned, details, board, parts = {}, {}, {}, {}, {}
    for key in order:
        source, views, zones, audit = states[key]
        audit = {**audit, "viewport_xyxy": list(audit["viewport_xyxy"])}
        if audit != original["inputs"][key]:
            raise ValueError("Original comparison identities changed")
        raw, target = source["mp4_off"], source["preview_off"]
        confirm_prior(prior, original, key, raw)
        learn, holdout, groups = block_masks(zones["full_inner"])
        params = fit_geometry(raw, target, learn)
        corrected = warp(raw, params)
        np.testing.assert_array_equal(warp(raw, np.zeros(4)), raw)
        before = bypass_metrics(raw, target, holdout, groups)
        after = bypass_metrics(corrected, target, holdout, groups)
        details[key] = {
            "horizontal_vertical_shift_and_edge_scale_px": params.tolist(),
            "raw": before, "aligned": after, "fraction_mae_removed": 1 - after["rgb_mae"] / before["rgb_mae"],
        }
        aligned[key] = corrected
        parts[key] = learn, holdout, groups
        baseline[key] = {}
        for role in GRADES:
            leaf = f"{role}-mp4_off-{key}-shared.png"
            if digest(prior / leaf) != original["png_sha256"][leaf]:
                raise ValueError("Changed prior rendered PNG")
            with Image.open(prior / leaf) as picture:
                baseline[key][role] = np.array(picture.convert("RGB"))
        save(out / f"{key}-geometry.png", corrected)
        board[key] = {"native bypass": views["off"], "actual MP4": raw, "actual MP4 aligned": corrected}
    panel(out / "bypass-comparison.png", {key: board[key] for key in sorted(board)})
    grades = grade(out, states, aligned, original, baseline, parts, reverse)
    answers = {
        "passed_bypass": all(row["fraction_mae_removed"] >= .25 for row in details.values()),
        "passed_full_replay": all(row["adjusted"]["passes"] and row["external_max"] <= 1
                                  for grade in grades.values() for row in grade["cases"].values()),
        "synthetic_control": control, "bypass": details, "grades": grades, "prior_receipt_sha256": PREVIOUS,
        "script_sha256": digest(Path(__file__)), "protocol_sha256": digest(PROTOCOL),
        "png_sha256": {file.name: digest(file) for file in sorted(out.glob("*.png"))},
    }
    elapsed = monotonic() - start
    if elapsed > 120:
        raise TimeoutError("Bypass geometry comparison exceeded its budget")
    (out / "results.json").write_text(json.dumps(answers, indent=2, sort_keys=True, allow_nan=False) + "\n",
                                     encoding="utf-8")
    print(f"Bypass gate {answers['passed_bypass']}, full replay gate {answers['passed_full_replay']},"
          f" {elapsed:.2f} seconds", flush=True)


if __name__ == "__main__":
    parser = ArgumentParser(description=__doc__)
    for name in ("base", "docs", "prior", "out"):
        parser.add_argument(name, type=Path)
    parser.add_argument("--reverse", action="store_true")
    run(**vars(parser.parse_args()))
