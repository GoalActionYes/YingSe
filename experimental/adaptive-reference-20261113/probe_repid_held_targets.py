"""Check fixed REPID replay on two new target photos, with normal workbench controls."""

from argparse import ArgumentParser
from io import BytesIO
from pathlib import Path

import cv2
import numpy as np
from PIL import Image, ImageCms, ImageOps
import torch

from probe_commons_authored_portrait_replay import admit, measure, pixels, regions, replay
from probe_repid_shared_temperature_replay import (
    CHECKPOINT, HASHES, STABLE_SHA, STRENGTH, ZONES, Case, Picture, digest,
    export_cases, panel, read_export, record_routes, research13, serving, stable,
)
from probe_target_mirror_chroma import json_to
from segment import Segmenter
from spatial_render import finish_spatial


TARGETS = {
    "4383": ("1a8626c5964804fa8cd14846cc9b3bc20926c9ff71db05b3a8ff5297bf4e063e",
             "506a5e610c93e0e63d20f3a182164beb5b6fff900d19c8cc328e6c07ed4b100d"),
    "4639": ("9fcb1822369c51352aaad93bafacad31239d18dd0052d1843e2e226f5b9e15d8",
             "efbdf367366b7f747fca29c42da76d46d8c77a6b2ba73dc231962424293c5ab8"),
}


def prepare(source, prepared, key, state, checksum):
    name = f"{key}-{state}"
    jpeg = source / f"{name}.jpeg"
    if digest(jpeg) != checksum:
        raise ValueError(f"Unexpected JPEG identity: {name}")
    with Image.open(jpeg) as image:
        profile = image.info.get("icc_profile")
        if image.format != "JPEG" or not profile:
            raise ValueError(f"Missing JPEG color profile: {name}")
        oriented = ImageOps.exif_transpose(image).convert("RGB")
        rgb = ImageCms.profileToProfile(oriented, ImageCms.ImageCmsProfile(BytesIO(profile)),
                                        ImageCms.createProfile("sRGB"), outputMode="RGB")
        native_size = rgb.size
        size = tuple(round(edge * 768 / max(native_size)) for edge in native_size)
        resized = rgb.resize(size, Image.Resampling.BICUBIC)
    path = prepared / f"{name}.png"
    Image.fromarray(np.asarray(resized)).save(path)
    picture = Picture(path, digest(path))
    return picture, {"jpeg": checksum, "png": picture.sha256, "native_size": native_size, "size": size}


def workbench_frames(out, receipts, tag, target, base):
    frames = {"original": base}
    identity = {}
    for label, receipt in receipts.items():
        checksum = receipt["identities"][target.sha256]
        same = read_export(out / label / f"identity-{target.sha256}.png", checksum, base.shape)
        identity[label] = bool(np.array_equal(same, base))
        for role, state in (("original", "off"), ("plus25", "on")):
            record = receipt["outputs"][tag][role]
            path = out / label / "cases" / tag / f"{role}.png"
            frames[f"{label}-{state}"] = read_export(path, record["output"], base.shape)
    frames["half"] = finish_spatial(base, frames["13-on"], .5)
    return frames, identity


def score(frames, areas):
    base, truth = frames["original"], frames["desired"]
    scores = {arm: {name: measure(frame, base, truth, mask) for name, mask in areas.items()}
              for arm, frame in frames.items() if not arm.endswith("-off")}
    switches = {arm: {name: measure(frames[f"{arm}-on"], base, truth, mask,
                                    before=frames[f"{arm}-off"]) for name, mask in areas.items()}
                for arm in ("stable", "13")}
    cubic = scores.get("cubic", {})
    checks = {}
    for name in ZONES:
        row = cubic.get(name, {})
        checks[f"{name}_mae"] = bool(row.get("available") and row["mae"] <= 3)
        projection = row.get("projection")
        checks[f"{name}_projection"] = bool(row.get("available") and
                                             (projection is None or .75 <= projection <= 1.25))
    best = min(scores[arm]["whole"]["mae"] for arm in ("stable-on", "13-on", "half"))
    checks["whole_gain"] = bool(cubic and cubic["whole"]["mae"] <= best - .25)
    return scores, switches, checks


def run(source, out):
    cv2.setNumThreads(1)
    torch.set_num_threads(4)
    prepared = out / "inputs"
    out.mkdir()
    prepared.mkdir()
    refs, targets, inputs, geometry = {}, {}, {}, {}
    for key, checksums in HASHES.items():
        refs[key] = {}
        for state, checksum in zip(("original", "plus25"), checksums, strict=True):
            refs[key][state], inputs[f"{key}-{state}"] = prepare(source, prepared, key, state, checksum)
        geometry[key], ok = admit(pixels(refs[key]["original"]), pixels(refs[key]["plus25"]))
        if not ok:
            raise ValueError(f"Previously verified reference is no longer aligned: {key}")
    for key, checksums in TARGETS.items():
        targets[key], inputs[f"{key}-original"] = prepare(source, prepared, key, "original", checksums[0])
    directions = {f"{donor}-to-{target}": (donor, target) for target in targets for donor in refs}
    cases = {tag: Case(targets[target], refs[donor], {}) for tag, (donor, target) in directions.items()}
    receipts = {}
    for label, factory in (("stable", stable), ("13", research13)):
        folder = out / label
        with serving(factory(folder)) as server:
            receipts[label] = export_cases(server, folder, cases)
        record_routes(folder, receipts[label])

    renders, fits = {}, {}
    for tag, (donor, target) in directions.items():
        base = pixels(targets[target])
        new, fit = replay(pixels(refs[donor]["original"]), pixels(refs[donor]["plus25"]), base)
        frames, identity = workbench_frames(out, receipts, tag, targets[target], base)
        if new is not None:
            frames["cubic"] = new
        folder = out / tag
        folder.mkdir()
        files = {}
        for label, frame in frames.items():
            path = folder / f"{label}.png"
            Image.fromarray(frame).save(path)
            files[label] = digest(path)
        fits[tag] = {"fit": fit, "identity": identity, "files": files}
        renders[tag] = folder
    receipt = out / "render-receipt.json"
    json_to(receipt, {"workbenches": receipts, "inputs": inputs, "replay": fits})

    truths = {}
    for key, checksums in TARGETS.items():
        edited, inputs[f"{key}-plus25"] = prepare(source, prepared, key, "plus25", checksums[1])
        before, after = pixels(targets[key]), pixels(edited)
        if inputs[f"{key}-original"]["native_size"] != inputs[f"{key}-plus25"]["native_size"] or before.shape != after.shape:
            geometry[key] = {"same_coordinates": False}
            continue
        geometry[key], ok = admit(before, after)
        if ok:
            truths[key] = finish_spatial(before, after, STRENGTH)

    result, boards = {}, {}
    segmenter = Segmenter()
    try:
        areas = {key: regions(segmenter, pixels(target)) for key, target in targets.items() if key in truths}
        for tag, (donor, target) in directions.items():
            folder = renders[tag]
            fit = fits[tag]
            row = result[tag] = {"source": donor, "target": target, **fit, "passed": False}
            if target not in truths:
                row["reason"] = "The new target pair is not aligned"
                continue
            base = pixels(targets[target])
            frames = {label: read_export(folder / f"{label}.png", checksum, base.shape)
                      for label, checksum in fit["files"].items()}
            frames["desired"] = truths[target]
            Image.fromarray(truths[target]).save(folder / "desired.png")
            np.savez_compressed(folder / "areas.npz", **areas[target])
            row["desired_png"] = digest(folder / "desired.png")
            row["scores"], row["switches"], row["checks"] = score(frames, areas[target])
            row["passed"] = all(fit["identity"].values()) and all(row["checks"].values())
            boards[tag] = {arm: frames[arm] for arm in ("original", "13-on", "half", "cubic", "desired")
                           if arm in frames}
    finally:
        segmenter.close()
    json_to(out / "results.json", {"models": {"stable": STABLE_SHA, "13": CHECKPOINT},
             "strength": STRENGTH, "geometry": geometry, "inputs": inputs, "pairs": result,
             "all_passed": all(row["passed"] for row in result.values()), "receipt": digest(receipt),
             "panel": panel(out / "compare.png", boards) if boards else None})


if __name__ == "__main__":
    parser = ArgumentParser(description=__doc__)
    parser.add_argument("input", type=Path)
    parser.add_argument("output", type=Path)
    args = parser.parse_args()
    run(args.input, args.output)
