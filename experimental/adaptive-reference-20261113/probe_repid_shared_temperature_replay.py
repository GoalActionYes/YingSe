"""Compare fixed ordinary workbenches and two offline replays of REPID +25."""

from argparse import ArgumentParser
from io import BytesIO
import json
from pathlib import Path

import cv2
import numpy as np
from PIL import Image, ImageCms, ImageOps
import torch

from probe_commons_authored_portrait_replay import admit, measure, pixels, regions, replay
from probe_gros_local_editor_channel import serving
from probe_target_mirror_chroma import panel
from probe_warmth_development_workbench import (
    CHECKPOINT, STABLE_SHA, STRENGTH, Case, Picture, digest, export_cases, read_export,
    record_routes, research13, stable,
)
from segment import Segmenter
from spatial_render import finish_spatial


HASHES = {
    "1831": ("2c95d8755750074d03afab25c52c9ed7bfdbea4a23c25ec62bef1cb152ab057f",
             "95f9a0c0d78e9f4696fe38f1a8ac9987456017a065cc6400e90f2ffa4cf9876e"),
    "0804": ("58cd495053338e493cf7e2098b796e1081dd06dad278611e718f81c248a3a58d",
             "2f1757d760b369dd7fad489035001c5cc6d0aca106e8487231dfc42d6d842d0d"),
}
PAIRS = (("1831", "0804"), ("0804", "1831"))
ZONES = ("whole", "face", "pale")


def prepare(source, output):
    output.mkdir()
    photos = {}
    identity = {}
    for case, checksums in HASHES.items():
        photos[case], identity[case] = {}, {}
        for state, checksum in zip(("original", "plus25"), checksums, strict=True):
            name = f"{case}-{state}"
            path = source / f"{name}.jpeg"
            if digest(path) != checksum:
                raise ValueError(f"Unexpected JPEG: {name}")
            with Image.open(path) as photo:
                profile = photo.info.get("icc_profile")
                rgb = ImageOps.exif_transpose(photo).convert("RGB")
                if not profile or rgb.size != (3072, 2048):
                    raise ValueError(f"Unexpected dimensions or ICC: {name}")
                rgb = ImageCms.profileToProfile(rgb, ImageCms.ImageCmsProfile(BytesIO(profile)),
                                               ImageCms.createProfile("sRGB"), outputMode="RGB")
                size = tuple(round(axis * 768 / max(rgb.size)) for axis in rgb.size)
                rgb = rgb.resize(size, Image.Resampling.BICUBIC)
            png = output / f"{name}.png"
            Image.fromarray(np.asarray(rgb)).save(png)
            photos[case][state] = Picture(png, digest(png))
            identity[case][state] = {"jpeg": checksum, "png": digest(png)}
    return photos, identity


def monotone_curve(before, after):
    counts = np.bincount(before, minlength=256)
    sums = np.bincount(before, weights=after, minlength=256)
    observed = np.flatnonzero(counts)
    blocks = []
    for index, level in enumerate(observed):
        blocks.append((index, index + 1, counts[level], sums[level]))
        while len(blocks) >= 2:
            left, right = blocks[-2:]
            if left[3]/left[2] <= right[3]/right[2]:
                break
            blocks[-2:] = [(left[0], right[1], left[2]+right[2], left[3]+right[3])]
    fitted = np.empty(len(observed))
    for start, end, count, total in blocks:
        fitted[start:end] = total/count
    levels = np.arange(256)
    curve = np.interp(levels, observed, fitted)
    curve[:observed[0]] = fitted[0] + levels[:observed[0]] - observed[0]
    curve[observed[-1]+1:] = fitted[-1] + levels[observed[-1]+1:] - observed[-1]
    return np.rint(curve).clip(0, 255).astype(np.uint8)


def predict(image, curves):
    return np.stack([curves[c][image[..., c]] for c in range(3)], axis=-1)


def paired_monotone(reference, edited, target):
    yy, xx = np.indices(reference.shape[:2])
    train = (xx//16 + yy//16) % 2 == 0
    curves = [monotone_curve(reference[..., c][train], edited[..., c][train]) for c in range(3)]
    error = np.abs(predict(reference, curves).astype(np.int16)-edited)[~train]
    stats = {"mae": float(error.mean()), "p95": float(np.quantile(error, .95)),
             "pixels": int((~train).sum())}
    stats["accepted"] = stats["mae"] <= 3
    return (finish_spatial(target, predict(target, curves), STRENGTH) if stats["accepted"] else None), stats


def controls():
    grid = np.tile(np.arange(256, dtype=np.uint8).reshape(16, 16), (2, 2))
    original = np.stack([grid, 255-grid, grid], axis=-1)
    offset = np.array([9, 4, -5], dtype=np.int16)
    expected = (original.astype(np.int16)+offset).clip(0, 255).astype(np.uint8)
    for edited in (original, expected):
        rendered, fit = paired_monotone(original, edited, original)
        assert fit["mae"] == 0
        np.testing.assert_array_equal(rendered, finish_spatial(original, edited, STRENGTH))


def passing(scores):
    current = scores["monotone"]
    for zone in ZONES:
        row = current[zone]
        if not row["available"] or row["mae"] > 3:
            return False
        if row["projection"] is not None and not .75 <= row["projection"] <= 1.25:
            return False
    baselines = [scores[arm]["whole"]["mae"] for arm in ("stable-on", "13-on", "half")]
    if "cubic" in scores:
        baselines.append(scores["cubic"]["whole"]["mae"])
        for zone in ("face", "pale"):
            old = scores["cubic"][zone]
            if old["available"] and old["mae"] <= 3 and current[zone]["mae"] > old["mae"] + .1:
                return False
    return current["whole"]["mae"] <= min(baselines) - .25


def run(source, output):
    cv2.setNumThreads(1)
    torch.set_num_threads(4)
    controls()
    output.mkdir()
    photos, identity = prepare(source, output / "inputs")
    cases = {target: Case(photos[target]["original"], photos[donor], {}) for donor, target in PAIRS}
    receipts = {}
    for name, factory in (("stable", stable), ("13", research13)):
        root = output / name
        with serving(factory(root)) as server:
            receipts[name] = export_cases(server, root, cases)
        record_routes(root, receipts[name])

    fitting, geometry = {}, {}
    for donor, target in PAIRS:
        reference, edited = (pixels(photos[donor][role]) for role in ("original", "plus25"))
        geometry[donor], ok = admit(reference, edited)
        if not ok:
            raise ValueError(f"Reference files are not aligned: {donor}")
        target_image = pixels(photos[target]["original"])
        folder = output / target
        folder.mkdir()
        fitting[target] = {}
        for arm, operation in (("cubic", replay), ("monotone", paired_monotone)):
            frame, stats = operation(reference, edited, target_image)
            row = {"fit": stats, "png": None}
            if frame is not None:
                path = folder / f"{arm}.png"
                Image.fromarray(frame).save(path)
                row["png"] = digest(path)
            fitting[target][arm] = row
    receipt_path = output / "render-receipt.json"
    receipt = {"workbenches": receipts, "fit": fitting, "input": identity}
    receipt_path.write_text(json.dumps(receipt, indent=2)+"\n", encoding="utf-8")

    report, boards = {}, {}
    segmenter = Segmenter()
    try:
        for donor, target in PAIRS:
            base = pixels(photos[target]["original"])
            truth = finish_spatial(base, pixels(photos[target]["plus25"]), STRENGTH)
            zones = regions(segmenter, base)
            frames = {"original": base, "desired": truth}
            for arm, receipt in receipts.items():
                checksum = photos[target]["original"].sha256
                same = read_export(output / arm / f"identity-{checksum}.png",
                                   receipt["identities"][checksum], base.shape)
                np.testing.assert_array_equal(same, base)
                for role, state in (("original", "off"), ("plus25", "on")):
                    file = output / arm / "cases" / target / f"{role}.png"
                    row = receipt["outputs"][target][role]
                    frames[f"{arm}-{state}"] = read_export(file, row["output"], base.shape)
            frames["half"] = finish_spatial(base, frames["13-on"], .5)
            for arm, row in fitting[target].items():
                if row["png"] is not None:
                    frames[arm] = read_export(output / target / f"{arm}.png", row["png"], base.shape)
            scores = {arm: {zone: measure(frame, base, truth, mask) for zone, mask in zones.items()}
                      for arm, frame in frames.items() if not arm.endswith("-off")}
            switches = {arm: {
                zone: measure(frames[f"{arm}-on"], base, truth, mask, before=frames[f"{arm}-off"])
                for zone, mask in zones.items()
            } for arm in receipts}
            folder = output / target
            for arm, frame in frames.items():
                Image.fromarray(frame).save(folder / f"{arm}.png")
            np.savez_compressed(folder / "areas.npz", **zones)
            report[target] = {
                "reference": donor, "scores": scores, "switches": switches,
                "passed": "monotone" in scores and passing(scores),
                "files": {arm: digest(folder / f"{arm}.png") for arm in frames},
            }
            boards[target] = {arm: frames[arm] for arm in
                              ("original", "13-on", "cubic", "monotone", "desired")
                              if arm in frames}
    finally:
        segmenter.close()

    result = {"models": {"stable": STABLE_SHA, "13": CHECKPOINT}, "strength": STRENGTH,
              "pairs": report, "reference_geometry": geometry, "fit": fitting,
              "both_passed": all(case["passed"] for case in report.values()),
              "receipt": digest(receipt_path), "panel": panel(output / "compare.png", boards)}
    (output / "results.json").write_text(json.dumps(result, indent=2, allow_nan=False)+"\n", encoding="utf-8")


if __name__ == "__main__":
    parser = ArgumentParser(description=__doc__)
    parser.add_argument("input", type=Path)
    parser.add_argument("output", type=Path)
    arguments = parser.parse_args()
    run(arguments.input, arguments.output)
