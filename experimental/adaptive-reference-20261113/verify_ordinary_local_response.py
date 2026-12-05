"""Verify frozen two-image results and bound any offline blend of their two exports."""

from argparse import ArgumentParser
import json
from pathlib import Path

import numpy as np

from probe_authored_portrait_axis_limits import REPID, REPID_MASKS, checked_record
from probe_commons_authored_portrait_replay import regions
from probe_ordinary_local_response import GROUPS, PROTOCOL
from probe_sage_gallery_colour_replay import MANIFEST_SHA
from probe_target_mirror_chroma import checked_json, checked_rgb, digest, json_to
from probe_warmth_development_workbench import STRENGTH
from segment import Segmenter
from spatial_render import finish_spatial


def minimum_segment(left, right, desired):
    slope = right - left
    offsets = np.divide(desired - left, slope, out=np.zeros_like(left), where=slope != 0)
    points = np.clip(np.c_[np.zeros(len(left)), np.ones(len(left)), offsets], 0, 1)
    trials = np.abs(left[:, None, :] + points[:, :, None] * slope[:, None, :] - desired[:, None, :])
    return float(trials.mean(axis=-1).min(axis=1).mean())


def region_bound(stable, adaptive, expected, original, mask):
    left, right, goal, origin = [image[mask].astype(np.float64) for image in
                                 (stable, adaptive, expected, original)]
    delta = goal - origin
    denominator = np.square(delta).sum()
    largest_dot = np.maximum(np.sum((left - origin) * delta, axis=1), np.sum((right - origin) * delta, axis=1))
    projection = float(largest_dot.sum() / denominator) if denominator and np.abs(delta).mean() >= 1 else None
    return {"minimum_mae": minimum_segment(left, right, goal), "maximum_projection": projection}


def score_inputs(base, group, token, original, manifest, repid, selector):
    if group == "gallery":
        name = f"{token}_result.jpg"
        image = checked_rgb(base / "sage-gallery-source-20261205" / name, manifest[name])
        return finish_spatial(original, image, STRENGTH), regions(selector, original)
    subject, state = token.split("/")
    folder = base / REPID / subject
    expected = original if state == "original" else checked_rgb(folder / "desired.png", repid[subject]["files"]["desired"])
    mask_path = folder / "areas.npz"
    if digest(mask_path) != REPID_MASKS[subject]:
        raise ValueError(f"Changed REPID mask: {subject}")
    with np.load(mask_path, allow_pickle=False) as archive:
        masks = {k: archive[k] for k in archive.files}
    return expected, masks


def check_item(photos, item, masks, original, expected):
    measurements = 0
    for arm in ("local", "uniform"):
        for region, summary in item["scores"][arm]["regions"].items():
            mask = masks[region]
            if summary["pixels"] != int(mask.sum()):
                raise ValueError(f"Changed scored region: {region}")
            if not summary["available"]:
                continue
            actual, desired, origin = (image[mask].astype(np.float64) for image in (photos[arm], expected, original))
            np.testing.assert_allclose(np.abs(actual - desired).mean(), summary["mae"], atol=1e-12, rtol=0)
            if summary["projection"] is not None:
                projection = np.sum((actual - origin) * (desired - origin)) / np.sum((desired - origin)**2)
                np.testing.assert_allclose(projection, summary["projection"], atol=1e-12, rtol=0)
            measurements += 1
    return measurements


def run(base, left, right):
    paths = (left, right)
    records = [json.loads((path / "results.json").read_bytes()) for path in paths]
    a, b = ({key: value for key, value in record.items() if key != "predictions"} for record in records)
    if a != b or a["protocol"] != digest(PROTOCOL) or a["script"] != digest(PROTOCOL.with_name("probe_ordinary_local_response.py")):
        raise ValueError("Results or protocol differ across the two runs")
    predictions = [checked_json(path / "predictions.json", record["predictions"]) for path, record in zip(paths, records)]
    if predictions[0] != predictions[1]:
        raise ValueError("Predictions do not agree across runs")
    gallery = base / "sage-gallery-source-20261205"
    manifest = {row["file"]: row["sha256"] for row in checked_json(gallery / "manifest.json", MANIFEST_SHA)}
    repid = checked_record(base, "repid_report")["pairs"]
    checked, bounds = {"candidate_pngs": 0, "regional_scores": 0}, {}
    selector = Segmenter()
    try:
        for path, rows in zip(paths, predictions):
            for group in GROUPS:
                if digest(path / f"{group}-compare.png") != a["charts"][group]:
                    raise ValueError(f"Different comparison board: {group}")
            for key, row in rows.items():
                group, token = key.split("/", 1)
                case = path / key
                original = checked_rgb(case / "original.png", row["original"])
                photos = {arm: checked_rgb(case / f"{arm}.png", identity) for arm, identity in row["out"].items()}
                checked["candidate_pngs"] += 2
                item = a["cases"][key]
                if not item["aligned"]:
                    continue
                expected, masks = score_inputs(base, group, token, original, manifest, repid, selector)
                checked["regional_scores"] += check_item(photos, item, masks, original, expected)
                if path == left:
                    bounds[key] = {region: region_bound(photos["stable"], photos["13"], expected, original, masks[region])
                                   for region, value in item["scores"]["local"]["regions"].items()
                                   if value["available"] and region in ("face", "pale", "whole")}
    finally:
        selector.close()
    data = {**a, "verified": checked, "offline_mixture_bounds": bounds,
            "runs": {path.name: {"results": digest(path / "results.json"), "predictions": record["predictions"]}
                     for path, record in zip(paths, records)}}
    json_to(left / "verified-summary.json", data)
    print("Verified", checked, "bounds", len(bounds), flush=True)


if __name__ == "__main__":
    parser = ArgumentParser(description=__doc__)
    for name in ("base", "left", "right"):
        parser.add_argument(name, type=Path)
    run(**vars(parser.parse_args()))
