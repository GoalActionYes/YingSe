"""Compare one near-endpoint training rule with archived REPID cubic replay."""

from argparse import ArgumentParser
from pathlib import Path

import numpy as np
from PIL import Image

from probe_aligned_cubic_pilot import cubic_mapping, learn
from probe_commons_authored_portrait_replay import measure
from probe_repid_held_targets import STRENGTH, ZONES
from probe_target_mirror_chroma import checked_json, checked_rgb, digest, json_to, panel
from reference_color_app.lut import apply_mapping
from spatial_render import finish_spatial


ARCHIVE_SHA = "aabfdaa2da58d78c1d8c3d748c08d9118b372873480f4dd619863ae8cfb3eea9"
AREAS_SHA = {
    "4383": "84c24feda8d05ec0914a307102c5b9ba49604c9915a3f1c9aeb7e971c88bf1f2",
    "4639": "5d4c86cc0294faf4e4be1cbabf8db4528b58022eeabe44ef85116efde6a12819",
}
LUMA = np.array([.2126, .7152, .0722])
MARGINS = {"old": 2, "near-endpoint": 1}


def fit(before, after, margin):
    yy, xx = np.indices(before.shape[:2])
    train = (xx // 16 + yy // 16) % 2 == 0
    weights = learn(before, after, train.ravel(), endpoint_margin=margin)
    if weights is None:
        raise ValueError("Nonfinite or incomplete fit")
    mapping = cubic_mapping(weights)
    predicted = apply_mapping(before, mapping, 1)
    delta = np.subtract(predicted, after, dtype=np.int16)
    used = train[..., None] & (after > margin) & (after < 255 - margin)
    return mapping, {"reference_holdout_mae": float(np.abs(delta[~train]).mean()),
                     "fit_channel_samples": used.sum(axis=(0, 1)).tolist()}


def export(source, mapping):
    return finish_spatial(source, apply_mapping(source, mapping, 1), STRENGTH)


def check_controls():
    axis = np.arange(16, 240, 14, dtype=np.uint8)
    rgb = np.stack(np.meshgrid(axis, axis, axis, indexing="ij"), axis=-1).reshape(64, 64, 3)
    edited = (rgb.astype(np.int16) + np.array([7, 3, -5])).astype(np.uint8)
    for arm, margin in MARGINS.items():
        for image in (rgb, edited):
            mapping, _ = fit(rgb, image, margin)
            expected = finish_spatial(rgb, image, STRENGTH)
            if not np.array_equal(export(rgb, mapping), expected):
                raise ValueError(f"Uniform or identity control changed: {arm}")


def zone_score(grade, original, truth, mask):
    row = measure(grade, original, truth, mask)
    if row["available"]:
        luma_error = np.abs(np.subtract(grade[mask], truth[mask], dtype=np.int16) @ LUMA)
        row.update(luma_mae=float(luma_error.mean()), luma_p95=float(np.quantile(luma_error, .95)))
        source = original[mask]
        unwanted_zero = (source > 0) & (grade[mask] == 0) & (truth[mask] > 0)
        row["unwanted_zero"] = int(unwanted_zero.sum())
    return row


def gates(scores, baselines, holdout):
    old, new = scores["old"], scores["near-endpoint"]
    checks = {"reference_holdout": holdout <= 3}
    for zone in ZONES:
        b, a = old[zone], new[zone]
        response = a.get("projection")
        checks[zone] = (
            a["available"] and b["available"] and a["mae"] <= min(3, b["mae"] + .10)
            and (response is None or .75 <= response <= 1.25)
        )
    best = min(baselines[arm]["whole"]["mae"] for arm in ("stable-on", "13-on", "half"))
    checks["whole_gain"] = new["whole"]["mae"] <= best - .25
    before, after = old["shadow"], new["shadow"]
    checks["shadow_mae"] = before["available"] and after["available"] and before["mae"] - after["mae"] >= .25
    for metric in ("luma_mae", "luma_p95"):
        checks[f"shadow_{metric}"] = (
            before["available"] and after["available"] and after[metric] <= before[metric] + .10
        )
    return checks


def run(parent, out):
    archived = checked_json(parent / "results.json", ARCHIVE_SHA)
    check_controls()
    out.mkdir()
    models, source_stats, receipts = {}, {}, {}
    for donor in sorted({row["source"] for row in archived["pairs"].values()}):
        before, after = (checked_rgb(parent / "inputs" / f"{donor}-{state}.png",
                                    archived["inputs"][f"{donor}-{state}"]["png"])
                         for state in ("original", "plus25"))
        models[donor], source_stats[donor] = {}, {}
        for arm, margin in MARGINS.items():
            models[donor][arm], source_stats[donor][arm] = fit(before, after, margin)

    for key, source in archived["pairs"].items():
        original = checked_rgb(parent / key / "original.png", source["files"]["original"])
        folder = out / key
        folder.mkdir()
        receipts[key] = {}
        for arm, mapping in models[source["source"]].items():
            pixels = export(original, mapping)
            path = folder / f"{arm}.png"
            Image.fromarray(pixels).save(path)
            receipts[key][arm] = digest(path)
        if receipts[key]["old"] != source["files"]["cubic"]:
            old = checked_rgb(parent / key / "cubic.png", source["files"]["cubic"])
            np.testing.assert_array_equal(pixels_from_disk(folder / "old.png"), old)
    receipt_path = out / "render-receipt.json"
    json_to(receipt_path, receipts)

    results, boards = {}, {}
    for key, source in archived["pairs"].items():
        folder = out / key
        original = checked_rgb(parent / key / "original.png", source["files"]["original"])
        desired = checked_rgb(parent / key / "desired.png", source["desired_png"])
        arms = {arm: checked_rgb(folder / f"{arm}.png", receipts[key][arm]) for arm in MARGINS}
        mask_path = parent / key / "areas.npz"
        if digest(mask_path) != AREAS_SHA[source["target"]]:
            raise ValueError(f"Original score regions changed: {key}")
        with np.load(mask_path) as archive:
            masks = {name: archive[name] for name in ZONES}
        masks["shadow"] = original @ LUMA <= 32
        masks["shadow_face"] = masks["face"] & masks["shadow"]
        scores = {arm: {zone: zone_score(pixels, original, desired, mask) for zone, mask in masks.items()}
                  for arm, pixels in arms.items()}
        held_out = source_stats[source["source"]]["near-endpoint"]["reference_holdout_mae"]
        checks = gates(scores, source["scores"], held_out)
        results[key] = {"scores": scores, "checks": checks, "passed": all(checks.values()), "renders": receipts[key]}
        boards[key] = {"source": original, **arms, "published": desired}
    json_to(out / "results.json", {"archive": ARCHIVE_SHA, "strength": STRENGTH, "fits": source_stats,
                                  "cases": results, "all_passed": all(row["passed"] for row in results.values()),
                                  "receipt": digest(receipt_path), "panel": panel(out / "compare.png", boards)})


def pixels_from_disk(path):
    with Image.open(path) as image:
        return np.asarray(image)


if __name__ == "__main__":
    parser = ArgumentParser(description=__doc__)
    parser.add_argument("parent", type=Path)
    parser.add_argument("output", type=Path)
    args = parser.parse_args()
    run(args.parent, args.output)
