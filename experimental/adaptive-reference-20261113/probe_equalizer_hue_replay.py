"""Compare a hue-conditioned edit with a hue-invariant control on authored pairs."""

from argparse import ArgumentParser
from pathlib import Path
from time import monotonic
import json

import cv2
import numpy as np

from probe_darktable_author_wheel_portability import REGION_FILE
from probe_darktable_info_balance import output_metrics
from probe_rawmakase_warm_portraits import areas_for
from probe_target_mirror_chroma import checked_json, checked_rgb, digest, panel, save
from probe_warmth_development_workbench import STRENGTH
from spatial_render import finish_spatial


PROTOCOL = Path(__file__).with_name("equalizer-hue-replay-protocol.md")
SOURCE = "355afb7c34ecfc26ff36a3118b09c5575b258341787220f8a8bc67404c38393d"
ARMS = {"shared": 1, "by-hue": 8}


def lab(image):
    return cv2.cvtColor(image.astype(np.float32) / 255., cv2.COLOR_RGB2Lab)


def geometry(values):
    a, b = values[..., 1], values[..., 2]
    c = np.hypot(a, b)
    active = c >= 4
    divisor = np.where(active, c, 1.)
    return a / divisor, b / divisor, np.where(active, c / 32., 0.)


def design(values, knots):
    u, v, weight = geometry(values)
    if knots == 1:
        return weight[:, None]
    angle = np.mod(np.arctan2(v, u) * (knots / (2 * np.pi)), knots)
    left = np.floor(angle).astype(np.intp) % knots
    fraction = angle - np.floor(angle)
    rows = np.arange(len(values))
    features = np.zeros((len(rows), knots), dtype=np.float32)
    features[rows, left] = weight * (1 - fraction)
    features[rows, (left + 1) % knots] = weight * fraction
    return features


def checker(image):
    y, x = np.indices(image.shape[:2], sparse=True)
    return (y // 16 + x // 16) % 2 == 0


def fit(before, edited, mask, knots):
    original = lab(before)[mask]
    delta = lab(edited)[mask] - original
    u, v, _ = geometry(original)
    goals = np.stack((delta[:, 0], u * delta[:, 1] + v * delta[:, 2], u * delta[:, 2] - v * delta[:, 1]), axis=1)
    x = design(original, knots).astype(np.float64)
    lhs = x.T @ x + 16. * np.eye(knots)
    return np.linalg.solve(lhs, x.T @ goals)


def render(original, coefficients):
    if not coefficients.any():
        return original.copy()
    colors = lab(original)
    flat = colors.reshape(-1, 3)
    shift = (design(flat, len(coefficients)) @ coefficients).astype(np.float32)
    u, v, scale = geometry(flat)
    flat += np.stack((shift[:, 0], u * shift[:, 1] - v * shift[:, 2],
                      v * shift[:, 1] + u * shift[:, 2]), axis=1)
    rgb = cv2.cvtColor(colors, cv2.COLOR_Lab2RGB)
    encoded = np.rint(rgb.clip(0., 1.) * 255).astype(np.uint8)
    return np.where(scale.reshape(original.shape[:2])[:, :, None] > 0, encoded, original)


def regions_for(target, original, expected):
    bounds = json.loads(REGION_FILE.read_bytes())["home"] if target == "home" else {}
    regions = areas_for(original, bounds)
    shift = np.abs(expected.astype(np.int16) - original).mean(axis=2)
    regions.update(edited=shift >= 3, preserved=shift <= 1)
    return regions


def run(source, out, reverse):
    started = monotonic()
    saved = checked_json(source / "results.json", SOURCE)
    roles = saved["native"]
    images = {name: checked_rgb(source / "native" / f"{name}.png", row["sha256"]) for name, row in roles.items()}
    out.mkdir()
    calibrations, records, boards = {}, {}, {}
    for name in ("second", "first") if reverse else ("first", "second"):
        before, edited = (images[f"{name}-{state}"] for state in ("off", "on"))
        mask = checker(before)
        weights = {arm: fit(before, edited, mask, knots) for arm, knots in ARMS.items()}
        palettes = {arm: render(before, params) for arm, params in weights.items()}
        calibrations[name] = {
            arm: {"params": weights[arm].tolist(), "mae": float(np.abs(image[~mask].astype(np.int16) - edited[~mask]).mean())}
            for arm, image in palettes.items()}
        for item in calibrations[name].values():
            item["accepted"] = item["mae"] <= 3.
        for arm, knots in ARMS.items():
            identity = render(before, fit(before, before, mask, knots))
            np.testing.assert_array_equal(identity, before)
            calibrations[name][arm]["same_image"] = save(out / f"{name}-{arm}-same.png", identity)

    # Target effect pixels and annotations are read for evaluation after paired predictions are frozen.
    for key in sorted(saved["scores"], reverse=reverse):
        target, name = key.split("-from-")
        original = images[f"{target}-off"]
        prior = checked_rgb(source / "comparisons" / key / "paired.png", saved["scores"][key]["paired_sha"])
        predictions = {}
        for arm, trial in calibrations[name].items():
            result = render(original, np.array(trial["params"])) if trial["accepted"] else None
            frame = finish_spatial(original, result, STRENGTH) if result is not None else prior
            predictions[arm] = frame
        outputs = {arm: save(out / f"{key}-{arm}.png", frame) for arm, frame in predictions.items()}

        native = images[key]
        expected = finish_spatial(original, native, STRENGTH)
        areas = regions_for(target, original, expected)
        scores = {arm: output_metrics(original, expected, {"off": original, "on": frame}, areas)
                  for arm, frame in predictions.items()}
        target_train = checker(original)
        oracle = finish_spatial(original, render(original, fit(original, native, target_train, 8)), STRENGTH)
        held_out = {label: area & ~target_train for label, area in areas.items()}
        oracle_sha = save(out / f"{key}-oracle.png", oracle)
        oracle_scores = output_metrics(original, expected, {"off": original, "on": oracle}, held_out)
        for arm, frame in predictions.items():
            scores[arm]["same_holdout_as_oracle"] = output_metrics(original, expected, {"off": original, "on": frame}, held_out)
        boards[key] = {"paired cubic": prior, **predictions, "oracle": oracle, "native": expected}
        records[key] = {"scores": scores, "outputs": outputs,
                        "oracle_same_holdout": oracle_scores, "oracle_hash": oracle_sha}
        print(key, {arm: result["joint"] for arm, result in scores.items()}, flush=True)
        if monotonic() - started > 120:
            raise TimeoutError("Development budget exhausted")

    gray = np.full((16, 16, 3), 128, dtype=np.uint8)
    np.testing.assert_array_equal(render(gray, np.ones((8, 3))), gray)
    comparison = panel(out / "compare.png", dict(sorted(boards.items())))
    summary = {"source": SOURCE, "protocol": digest(PROTOCOL), "board": comparison, "cases": records,
               "calibrations": calibrations, "gray_preserved": True}
    (out / "results.json").write_text(json.dumps(summary, sort_keys=True, indent=2, allow_nan=False) + "\n",
                                      encoding="utf-8")
    print(f"Trial {monotonic() - started:.2f}s", flush=True)


if __name__ == "__main__":
    cv2.setNumThreads(1)
    parser = ArgumentParser(description=__doc__)
    parser.add_argument("source", type=Path)
    parser.add_argument("out", type=Path)
    parser.add_argument("--reverse", action="store_true")
    run(**vars(parser.parse_args()))
