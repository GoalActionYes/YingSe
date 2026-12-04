
"""Compare native output bit depth with the pre-display RGB of fixed exports."""
from argparse import ArgumentParser
import json
from pathlib import Path

import cv2
import numpy as np

from probe_aligned_cubic_pilot import design, learn
from probe_commons_authored_portrait_replay import pixels
from probe_lumiere_exposure_coverage import fixed_json, sample_checker
from probe_lumiere_grain_color_bound import image, pack, read_receipt
from probe_lumiere_portrait_stocks import REGIONS, STATES, STOCKS, text_digest
from probe_lutbench_shared_look_coverage import measure
from probe_rawmakase_warm_portraits import areas_for
from probe_signature_portrait_opposed_grades import passed_image
from probe_target_mirror_chroma import digest, json_to, panel, save
from probe_warmth_development_workbench import STRENGTH, Picture
from spatial_render import finish_spatial


SHAPE = (1100, 733)
ARMS = ("rgb8", "rgb16", "pre_display")
SAMPLES = 24576
PARENT_SHA = "626771e635e2bd71ac7222515e760d7be36773e907dbbdf5b24a5dde76e7a986"
PROTOCOL = Path(__file__).with_name("lumiere-display-headroom-protocol.md")


def signed_srgb(values):
    absolute = np.abs(values)
    result = np.where(absolute <= .0031308, 12.92 * absolute, 1.055 * absolute ** (1 / 2.4) - .055)
    return np.copysign(result, values)


def display(linear):
    c = linear.astype(np.float64)
    luma = c @ np.array([.2126, .7152, .0722])
    low, high = c.min(axis=-1), c.max(axis=-1)
    with np.errstate(divide="ignore", invalid="ignore"):
        shadow = np.where((low < 0) & (luma > 0), low / (low - luma), 0)
        highlight = np.where((high > 1) & (luma < 1), (high - 1) / (high - luma), 0)
    ratio = np.clip(np.maximum(shadow, highlight), 0, 1)[..., None]
    return signed_srgb(np.clip(c * (1 - ratio) + luma[..., None] * ratio, 0, 1))


def read_asset(folder, info, mode):
    path = folder / info["file"]
    raw = path.read_bytes()
    if digest(path) != info["sha256"] or (info["height"], info["width"]) != SHAPE:
        raise ValueError("Captured asset identity or dimensions changed")
    if mode == "pre_display":
        rgba = np.frombuffer(raw, dtype="<f4").reshape(*SHAPE, 4)
        if not np.isfinite(rgba).all() or (rgba[..., 3] != 1).any():
            raise ValueError("Pre-display readback is non-finite or not opaque")
        return rgba[..., :3].copy()
    if raw[:8] != b"\x89PNG\r\n\x1a\n" or raw[24] != 16:
        raise ValueError("Expected a real 16-bit PNG")
    photo = cv2.imdecode(np.frombuffer(raw, dtype=np.uint8), cv2.IMREAD_UNCHANGED)
    if photo.dtype != np.uint16 or photo.shape != (*SHAPE, 3):
        raise ValueError("Wrong high-bit-depth output layout")
    return photo[:, :, ::-1].copy()


def inputs(base, wide, pre, out):
    receipts = [read_receipt(folder) for folder in (base, wide, pre)]
    if any((r["tool"], r["source"]) != (receipts[0]["tool"], receipts[0]["source"]) for r in receipts):
        raise ValueError("Different tool or RAW provenance")
    collection, observed = {}, {}
    for name, base_photo in sorted(receipts[0]["photos"].items()):
        collection[name], observed[name] = {}, {}
        for state in STATES:
            ordinary, precise, floats = [r["photos"][name][state] for r in receipts]
            if ordinary["state"] != precise["state"] or ordinary["state"] != floats["state"]:
                raise ValueError(f"Changed rendering parameters: {name}/{state}")
            rgb8 = image(base, name, state, receipts[0])
            rgb16 = read_asset(wide, precise, "rgb16")
            linear = read_asset(pre, floats, "pre_display")
            absolute = np.abs(display(linear) * 255 - rgb16.astype(np.float64) / 257)
            quantized = np.abs(np.rint(rgb16.astype(np.float64) / 257) - rgb8)
            mae, p99, error8 = float(absolute.mean()), float(np.quantile(absolute, .99)), float(np.quantile(quantized, .99))
            if mae > .10 or p99 > .50 or error8 > 1:
                raise ValueError(f"Pixel stage identity failed: {name}/{state} {mae=} {p99=} {error8=}")
            observed[name][state] = {"rgb8": ordinary["sha256"], "rgb16": precise["sha256"],
                                      "pre_display": floats["sha256"], "transfer_mae_rgb8": mae, "transfer_p99_rgb8": p99,
                                      "rounded_native8_p99": error8}
            collection[name][state] = {"rgb8": rgb8, "rgb16": rgb16, "pre_display": linear}
    json_to(out / "capture-check.json", observed)
    return collection


def features(photo):
    return {"rgb8": photo["rgb8"].astype(np.float64) / 255,
            "rgb16": photo["rgb16"].astype(np.float64) / 65535,
            "pre_display": signed_srgb(photo["pre_display"].astype(np.float64))}


def apply(frame, weights):
    out = np.empty((*SHAPE, 3), np.uint8)
    for first in range(0, SHAPE[0], 64):
        band = frame[first:first+64]
        out[first:first+64] = np.rint(np.clip(band + design(band) @ weights, 0, 1) * 255).astype(np.uint8)
    return out


def render(collection, out, reverse):
    checker = sample_checker(SHAPE)
    candidates = np.flatnonzero(checker)
    selected = candidates[np.linspace(0, len(candidates) - 1, SAMPLES, dtype=int)]
    mask = np.ones(SAMPLES, dtype=bool)
    names = sorted(collection, reverse=reverse)
    rows = {}
    for target, ref in zip(names, reversed(names), strict=True):
        before = features(collection[ref]["clean"])
        base = collection[target]["clean"]["rgb8"]
        target_features = features(collection[target]["clean"])
        for stock in sorted(STOCKS, reverse=reverse):
            reference = collection[ref][stock]["rgb8"]
            label = f"{target}-from-{ref}-{stock}"
            rows[label] = {}
            for mode in ARMS:
                frame = before[mode]
                sample = frame.reshape(-1, 3)[selected] * 255
                weights = learn(sample, reference.reshape(-1, 3)[selected], mask)
                if weights is None:
                    raise ValueError(f"Cannot fit {label}/{mode}")
                calibration = apply(frame, weights)
                holdout = np.abs(calibration.astype(np.int16) - reference).reshape(-1, 3)[~checker]
                result = finish_spatial(base, apply(target_features[mode], weights), STRENGTH)
                file = f"{label}-{mode}.png"
                rows[label][mode] = {"file": file, "sha256": save(out / file, result),
                                      "holdout_mae": float(holdout.mean()), "holdout_p99": float(np.quantile(holdout, .99))}
    json_to(out / "predictions.json", dict(sorted(rows.items())))


def compare_shared(target, reference, area):
    rgb = target["rgb8"][area]
    target_codes, reference_codes = pack(rgb).ravel(), pack(reference["rgb8"]).ravel()
    rows = []
    for code, count in zip(*np.unique(target_codes, return_counts=True), strict=True):
        if count < 8:
            continue
        ref_mask = reference_codes == code
        if ref_mask.sum() < 8:
            continue
        target_mask = target_codes == code
        groups = [(target[k][area][target_mask], reference[k].reshape(-1, 3)[ref_mask])
                  for k in ("rgb16", "pre_display")]
        rgb16_targets, rgb16_refs = groups[0]
        linear_targets, linear_refs = groups[1]
        mid = lambda value: np.median(value, axis=0)
        out_of_range = lambda value: float(((value < 0) | (value > 1)).any(axis=1).mean())
        rows.append({"code": int(code), "target_pixels": int(count), "reference_pixels": int(ref_mask.sum()),
                     "native16_centroid_difference_rgb8": (np.abs(mid(rgb16_targets) - mid(rgb16_refs)) / 257).tolist(),
                     "raw_linear_target_centroid": mid(linear_targets).tolist(),
                     "raw_linear_reference_centroid": mid(linear_refs).tolist(),
                     "target_outside_srgb": out_of_range(linear_targets), "reference_outside_srgb": out_of_range(linear_refs)})
    return rows


def score(collection, parent, out):
    predictions = json.loads((out / "predictions.json").read_bytes())
    bounds = json.loads(REGIONS.read_bytes())
    rows, boards = {}, {}
    for label, modes in predictions.items():
        target, _, ref, stock = label.split("-")
        original = collection[target]["clean"]["rgb8"]
        truth = finish_spatial(original, collection[target][stock]["rgb8"], STRENGTH)
        areas = areas_for(original, bounds[target])
        row = {"original_replay": parent["cases"][label]["replay"]}
        board = {"original": original, "reference": collection[ref][stock]["rgb8"]}
        for mode, meta in modes.items():
            frame = pixels(Picture(out / meta["file"], meta["sha256"]))
            scores = {z: measure(frame, original, truth, mask) for z, mask in areas.items()}
            row[mode] = {**meta, "regions": scores, "pass": meta["holdout_mae"] <= 3 and passed_image(scores)}
            if mode != "rgb16":
                board[mode] = frame
        board["expected"] = truth
        boards[label] = board
        rows[label] = row
    common = {}
    for target, ref in (("statue", "home"), ("home", "statue")):
        photo = collection[target]["clean"]
        area = areas_for(photo["rgb8"], bounds[target])["light_material"]
        common[target] = {"area_pixels": int(area.sum()),
                          "colors": compare_shared(photo, collection[ref]["clean"], area)}
    json_to(out / "results.json", {"predictions_sha256": digest(out / "predictions.json"),
                                  "capture": json.loads((out / "capture-check.json").read_bytes()), "shared_colors": common,
                                  "protocol_sha256": text_digest(PROTOCOL), "regions_sha256": text_digest(REGIONS),
                                  "parent_sha256": PARENT_SHA, "cases": rows,
                                  "panel_sha256": panel(out / "compare.png", boards)})


def main():
    parser = ArgumentParser(description=__doc__)
    parser.add_argument("stage", choices=("render", "score"))
    for key in ("base", "wide", "pre", "previous", "out"):
        parser.add_argument(key, type=Path)
    parser.add_argument("--reverse", action="store_true")
    args = parser.parse_args()
    if args.stage == "render":
        args.out.mkdir()
        collection = inputs(args.base, args.wide, args.pre, args.out)
        render(collection, args.out, args.reverse)
    else:
        parent = fixed_json(args.previous / "results.json", PARENT_SHA)
        collection = inputs(args.base, args.wide, args.pre, args.out)
        score(collection, parent, args.out)


if __name__ == "__main__":
    main()
