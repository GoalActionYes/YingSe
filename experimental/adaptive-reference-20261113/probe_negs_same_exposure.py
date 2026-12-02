"""Compare two film renderings of the same exposures with ordinary YingSe exports."""

from argparse import ArgumentParser
from io import BytesIO
import json
from pathlib import Path
from time import monotonic

import numpy as np
from PIL import Image, ImageCms, ImageOps
import torch

from probe_commons_authored_portrait_replay import admit, measure, pixels, regions, replay
from probe_target_mirror_chroma import digest, panel
from probe_warmth_development_workbench import (
    CHECKPOINT, STABLE_SHA, STRENGTH, Case, Picture, export_cases, read_export,
    record_routes, research13, serving, stable,
)
from segment import Segmenter
from spatial_render import finish_spatial


PAIRS = (("DSC_2498", "IMG_0316"), ("IMG_0316", "IMG_4416"), ("IMG_4416", "DSC_2498"))
BASELINES = ("stable", "13", "half")


def write_json(path, data):
    path.write_text(json.dumps(data, indent=2, allow_nan=False) + "\n", encoding="utf-8")


def prepare(source, destination):
    receipt = json.loads((source / "render-receipt.json").read_bytes())
    destination.mkdir()
    photos, identity = {}, {}
    for name, _ in PAIRS:
        photos[name], identity[name] = {}, {}
        for state in ("before", "after"):
            filename = f"{name}-{state}.jpg"
            row = receipt["files"][filename]
            first, second = (source / run / filename for run in ("a", "b"))
            if first.stat().st_size != row["bytes"] or digest(first) != row["sha256"] or digest(second) != row["sha256"]:
                raise ValueError(f"Unverified independent film exports: {filename}")
            with Image.open(first) as photo:
                if photo.format != "JPEG":
                    raise ValueError(f"Unexpected format: {filename}")
                profile = photo.info.get("icc_profile")
                photo = ImageOps.exif_transpose(photo).convert("RGB")
                native_size = photo.size
                raw = receipt["identities"][name]
                if native_size != (raw["width"], raw["height"]) or not profile:
                    raise ValueError(f"Unexpected source dimensions or color profile: {filename}")
                photo = ImageCms.profileToProfile(photo, ImageCms.ImageCmsProfile(BytesIO(profile)),
                                                   ImageCms.createProfile("sRGB"), outputMode="RGB")
                photo = photo.resize(tuple(round(v * 768 / max(native_size)) for v in native_size),
                                     Image.Resampling.BICUBIC)
                output = destination / f"{name}-{state}.png"
                # Save the sRGB pixels without a time-dependent generated ICC header.
                Image.fromarray(np.asarray(photo)).save(output)
            photos[name][state] = Picture(output, digest(output))
            identity[name][state] = dict(jpeg_sha256=row["sha256"], native_size=native_size,
                                        png_sha256=digest(output), embedded_icc=bool(profile), source_dng=raw["sha256"])
    return photos, identity


def failures(scores):
    candidate = scores.get("replay")
    if candidate is None:
        return ["reference_fit_rejected"]
    reasons = []
    if candidate["whole"]["expected_mae"] < 1:
        reasons.append("whole:weak_external_style")
    for region, row in candidate.items():
        if not row["available"]:
            reasons.append(f"{region}:unmeasurable")
            continue
        if row["mae"] > 3:
            reasons.append(f"{region}:mae")
        if row["projection"] is not None and not .75 <= row["projection"] <= 1.25:
            reasons.append(f"{region}:projection")
        for baseline in BASELINES:
            prior = scores[baseline][region]["mae"]
            if region == "whole" and row["mae"] > min(.95 * prior, prior - .25):
                reasons.append(f"{region}:insufficient_gain_vs_{baseline}")
            if prior <= 3 and row["mae"] > prior + .1:
                reasons.append(f"{region}:regression_vs_{baseline}")
        if region in ("face", "pale") and row["mae"] >= scores["13"][region]["mae"]:
            reasons.append(f"{region}:no_gain_vs_13")
    return reasons


def run(source, out, zones_from=None):
    start = monotonic()
    torch.set_num_threads(4)
    out.mkdir()
    photos, identity = prepare(source, out / "inputs")
    originals = {name: pixels(pair["before"]) for name, pair in photos.items()}
    cases = {target: Case(photos[target]["before"], photos[donor], {}) for donor, target in PAIRS}
    receipts = {}
    if cases:
        for label, factory in (("stable", stable), ("13", research13)):
            directory = out / label
            with serving(factory(directory)) as server:
                receipts[label] = export_cases(server, directory, cases)
            record_routes(directory, receipts[label])
    fitted, geometry = {}, {}
    for donor, target in PAIRS:
        graded_reference = pixels(photos[donor]["after"])
        geometry[donor] = admit(originals[donor], graded_reference)
        if geometry[donor][1]:
            candidate, fit = replay(originals[donor], graded_reference, originals[target])
        else:
            candidate, fit = None, {"accepted": False, "reason": "reference_geometry"}
        if candidate is not None:
            Image.fromarray(candidate).save(out / f"replay-{target}.png")
        fitted[target] = dict(fit=fit, sha256=digest(out / f"replay-{target}.png") if candidate is not None else None)
    write_json(out / "render-receipt.json", dict(ordinary=receipts, replay=fitted))

    results, boards = {}, {}
    if cases:
        segmenter = Segmenter() if zones_from is None else None
        try:
            for donor, target in PAIRS:
                if not geometry[target][1]:
                    results[target] = dict(reference=donor, status="target_geometry_rejected", passed=False)
                    continue
                original = originals[target]
                expected = finish_spatial(original, pixels(photos[target]["after"]), STRENGTH)
                frames = {"original": original}
                for label, report in receipts.items():
                    checksum = photos[target]["before"].sha256
                    same = read_export(out / label / f"identity-{checksum}.png", report["identities"][checksum], original.shape)
                    np.testing.assert_array_equal(same, original)
                    entry = report["outputs"][target]["after"]
                    frames[label] = read_export(out / label / "cases" / target / "after.png", entry["output"], original.shape)
                frames["half"] = finish_spatial(original, frames["13"], .5)
                checksum = fitted[target]["sha256"]
                if checksum is not None:
                    frames["replay"] = read_export(out / f"replay-{target}.png", checksum, original.shape)
                frames["expected"] = expected
                if zones_from is None:
                    zone_masks = {name: mask for name, mask in regions(segmenter, original).items() if name != "outside"}
                else:
                    with np.load(zones_from / f"areas-{target}.npz") as registered:
                        zone_masks = {name: registered[name] for name in ("whole", "face", "pale")}
                    if any(mask.shape != original.shape[:2] for mask in zone_masks.values()):
                        raise ValueError(f"Frozen score region dimensions differ for {target}")
                np.savez_compressed(out / f"areas-{target}.npz", **zone_masks)
                scores = {label: {zone: measure(frame, original, expected, mask) for zone, mask in zone_masks.items()}
                          for label, frame in frames.items()}
                Image.fromarray(expected).save(out / f"expected-{target}.png")
                Image.fromarray(frames["half"]).save(out / f"half-{target}.png")
                failed_checks = failures(scores)
                results[target] = dict(reference=donor, status="scored", scores=scores, fit=fitted[target]["fit"],
                                       failed_checks=failed_checks, passed=not failed_checks)
                boards[f"{target} baselines"] = {"reference": pixels(photos[donor]["after"]),
                                                  **{key: frames[key] for key in ("original", *BASELINES)}}
                boards[f"{target} replay"] = {"reference": pixels(photos[donor]["after"]),
                                               **{key: frames[key] for key in ("original", "13", "replay", "expected")
                                                  if key in frames}}
        finally:
            if segmenter is not None:
                segmenter.close()

    count = sum(row["passed"] for row in results.values())
    report = dict(models={"stable": STABLE_SHA, "13": CHECKPOINT}, strength=STRENGTH,
                  inputs=identity, geometry=geometry, results=results, complete_passes=count,
                  proceed=count >= 2, receipt_sha256=digest(out / "render-receipt.json"))
    if boards:
        report["panel"] = panel(out / "comparison.png", boards)
    write_json(out / "results.json", report)
    print(f"{len(cases)} compared, {count} passed, {monotonic() - start:.2f}s", flush=True)


if __name__ == "__main__":
    parser = ArgumentParser(description=__doc__)
    parser.add_argument("source", type=Path)
    parser.add_argument("output", type=Path)
    parser.add_argument('--zones-from', type=Path)
    args = parser.parse_args()
    run(args.source, args.output, args.zones_from)
