"""Compare ordinary workbench exports with an offline reference-only edit replay."""

from argparse import ArgumentParser
from hashlib import sha1
from io import BytesIO
import json
from pathlib import Path
from time import monotonic

import cv2
import numpy as np
from PIL import Image, ImageCms, ImageOps
import torch

from probe_aligned_cubic_pilot import cubic_mapping, learn
from probe_face_conditioned_chroma import get_face
from probe_gros_local_editor_channel import serving
from probe_portrait_published_edits import diagnose_alignment
from probe_reference_relative_cast import digest
from probe_target_mirror_chroma import panel
from probe_warmth_development_workbench import (
    CHECKPOINT, STABLE_SHA, STRENGTH, Case, Picture, export_cases, read_export,
    record_routes, research13, stable,
)
from reference_color_app.lut import apply_mapping
from segment import Segmenter
from spatial_render import finish_spatial


PAIRS = (
    ("mavor", "yamamoto"),
    ("yamamoto", "baccarin"),
    ("baccarin", "mavor"),
)
EXPECTED = {
    "mavor": ("f554ba81ac382131140cf7ccb73e54e80873d193", "f4a2894dc557b23b9eba6b559d9ddb1df94db6be"),
    "yamamoto": ("1f1d44245476c9db7d5eb73778d04a76dc42d174", "1d35a47d6104fa43f97c9b8cbb40a3bf7af5e1c3"),
    "baccarin": ("afc7691328dc9c18bc6d3564e9a89af1c883570e", "0bcb177231c06946d23becfb2c16d06d05be23e1"),
}
LUMA = np.array([.2126, .7152, .0722])


def normalized(source, out):
    manifest = json.loads((source / "manifest.json").read_bytes())
    rows = {(row["case"], row["state"]): row for row in manifest}
    if len(manifest) != len(rows) or len(rows) != 6:
        raise ValueError("Expected six unique revisions")
    out.mkdir()
    photos, identities = {}, {}
    for name, expected in EXPECTED.items():
        photos[name], identities[name] = {}, {}
        for state, checksum in zip(("before", "after"), expected, strict=True):
            row = rows[name, state]
            name_on_disk = f"{name}-{state}"
            raw = (source / f"{name_on_disk}.jpg").read_bytes()
            if sha1(raw).hexdigest() != checksum or len(raw) != row["bytes"] or row["sha1"] != checksum:
                raise ValueError(f"Unexpected original bytes: {name_on_disk}")
            with Image.open(BytesIO(raw)) as original:
                if original.format != "JPEG" or original.size != (row["width"], row["height"]):
                    raise ValueError(f"Unexpected original image: {name_on_disk}")
                profile = original.info.get("icc_profile")
                rgb = ImageOps.exif_transpose(original).convert("RGB")
                if profile:
                    rgb = ImageCms.profileToProfile(rgb, ImageCms.ImageCmsProfile(BytesIO(profile)),
                                                    ImageCms.createProfile("sRGB"), outputMode="RGB")
                size = tuple(round(d * 768 / max(rgb.size)) for d in rgb.size)
                rgb = np.asarray(rgb.resize(size, Image.Resampling.BICUBIC))
            path = out / f"{name_on_disk}.png"
            Image.fromarray(rgb).save(path)
            photos[name][state] = Picture(path, digest(path))
            identities[name][state] = {
                "source_sha1": checksum, "bytes": len(raw), "png_sha256": digest(path),
                "shape": list(rgb.shape), "revision": row["revision"],
                "profile": "embedded_icc" if profile else "assumed_srgb",
            }
    return photos, identities


def pixels(picture):
    with Image.open(picture.path) as image:
        if digest(picture.path) != picture.sha256 or image.mode != "RGB" or image.format != "PNG":
            raise ValueError(f"Unexpected prepared image: {picture.path}")
        return np.asarray(image)


def admit(before, after):
    result = diagnose_alignment(before, after)
    return result, result["same_coordinates"] and max(map(abs, result["shift"])) <= 1


def fit_replay(reference_before, reference_after):
    yy, xx = np.indices(reference_before.shape[:2])
    train = (xx // 16 + yy // 16) % 2 == 0
    coefficients = learn(reference_before, reference_after, train.ravel())
    if coefficients is None:
        return None, {"accepted": False, "reason": "rank"}
    mapping = cubic_mapping(coefficients)
    reference_render = apply_mapping(reference_before, mapping, 1)
    error = np.abs(reference_render.astype(np.int16) - reference_after)[~train]
    fit = {"accepted": bool(error.mean() <= 3), "holdout_mae": float(error.mean()),
           "holdout_p95": float(np.quantile(error, .95)), "holdout_pixels": int((~train).sum())}
    return (mapping if fit["accepted"] else None), fit


def render_replay(target, mapping):
    return finish_spatial(target, apply_mapping(target, mapping, 1), STRENGTH)


def replay(reference_before, reference_after, target):
    mapping, fit = fit_replay(reference_before, reference_after)
    return (None if mapping is None else render_replay(target, mapping)), fit


def regions(segmenter, original):
    weight, _ = get_face(segmenter, original)
    face = weight >= .99
    surround = cv2.dilate((weight > 0).astype(np.uint8), np.ones((21, 21), np.uint8)).astype(bool)
    luma = original @ LUMA
    pale = (np.ptp(original, axis=-1) <= 22) & (luma >= 140) & (luma <= 245) & ~surround
    return {"whole": np.ones(face.shape, bool), "face": face, "pale": pale, "outside": ~surround}


def measure(frame, original, truth, area, before=None):
    count = int(area.sum())
    if count < 256:
        return {"pixels": count, "available": False}
    baseline = original if before is None else before
    predicted = frame[area].astype(np.float64) - baseline[area]
    expected = truth[area].astype(np.float64) - original[area]
    magnitude = float(np.abs(expected).mean())
    touches = ((frame[area] == 0) | (frame[area] == 255)) & ((baseline[area] > 0) & (baseline[area] < 255))
    return {
        "pixels": count, "available": True, "mae": float(np.abs(predicted - expected).mean()),
        "expected_mae": magnitude, "projection": float(np.vdot(predicted, expected) / np.vdot(expected, expected))
        if magnitude >= 1 else None,
        "luma_delta": float(np.median(predicted @ LUMA)),
        "red_blue_delta": float(np.median(predicted[:, 0] - predicted[:, 2])),
        "new_endpoint_channel_fraction": float(touches.mean()),
    }


def passed(scores):
    replay_scores = scores["replay"]
    if not all(row["available"] for row in replay_scores.values()):
        return False
    for zone, score in replay_scores.items():
        projection = score["projection"]
        if projection is not None and not .75 <= projection <= 1.25:
            return False
        for arm in ("stable", "13", "half"):
            other = scores[arm][zone]["mae"]
            if zone == "whole":
                if score["mae"] > min(3, .95 * other, other - .25):
                    return False
            elif other <= 3 and score["mae"] > other + .1:
                return False
    return True


def run(source, out):
    started = monotonic()
    torch.set_num_threads(4)
    out.mkdir()
    photos, identities = normalized(source, out / "inputs")
    cases = {target: Case(photos[target]["before"], photos[ref], {}) for ref, target in PAIRS}
    receipts = {}
    if cases:
        for name, factory in (("stable", stable), ("13", research13)):
            with serving(factory(out / name)) as server:
                receipts[name] = export_cases(server, out / name, cases)
            record_routes(out / name, receipts[name])
    geometry, replayed = {}, {}
    for ref, target in PAIRS:
        original = pixels(photos[target]["before"])
        donor_before, donor_after = (pixels(photos[ref][role]) for role in ("before", "after"))
        geometry[ref], ok = admit(donor_before, donor_after)
        frame, fit = replay(donor_before, donor_after, original) if ok else (
            None, {"accepted": False, "reason": "reference_geometry"}
        )
        path = out / f"replay-{target}.png"
        if frame is not None:
            Image.fromarray(frame).save(path)
        replayed[target] = {"reference": ref, "fit": fit, "output_sha256": digest(path) if frame is not None else None}
    render_receipt = {"ordinary_workbenches": receipts, "offline_reference_replay": replayed}
    (out / "render-receipt.json").write_text(json.dumps(render_receipt, indent=2) + "\n", encoding="utf-8")

    results, boards = {}, {}
    segmenter = Segmenter()
    try:
        for ref, target in PAIRS:
            original = pixels(photos[target]["before"])
            if not admit(original, pixels(photos[target]["after"]))[1]:
                results[target] = {"reference": ref, "status": "target_geometry", "passed": False}
                continue
            donor_before, donor_after = (pixels(photos[ref][role]) for role in ("before", "after"))
            trace = replayed[target]
            fit = trace["fit"]
            fit_frame = None
            if trace["output_sha256"] is not None:
                fit_frame = read_export(out / f"replay-{target}.png", trace["output_sha256"], original.shape)
            own = {}
            for name in receipts:
                record = receipts[name]
                same = read_export(out / name / f"identity-{photos[target]['before'].sha256}.png",
                                   record["identities"][photos[target]["before"].sha256], original.shape)
                np.testing.assert_array_equal(original, same)
                own[name] = {
                    role: read_export(out / name / "cases" / target / f"{role}.png",
                                      record["outputs"][target][role]["output"], original.shape)
                    for role in ("before", "after")
                }
            arms = {"original": original, "stable": own["stable"]["after"], "13": own["13"]["after"],
                    "half": finish_spatial(original, own["13"]["after"], .5)}
            if fit_frame is not None:
                arms["replay"] = fit_frame
            truth = finish_spatial(original, pixels(photos[target]["after"]), STRENGTH)
            areas = regions(segmenter, original)
            folder = out / "comparison" / target
            folder.mkdir(parents=True)
            arrays = {**arms, "expected": truth}
            for key, array in arrays.items():
                Image.fromarray(array).save(folder / f"{key}.png")
            np.savez_compressed(folder / "areas.npz", **areas)
            scores = {name: {zone: measure(frame, original, truth, area) for zone, area in areas.items()}
                      for name, frame in arrays.items()}
            switched = {name: {
                zone: measure(frame["after"], original, truth, area, before=frame["before"])
                for zone, area in areas.items()
            } for name, frame in own.items()}
            results[target] = {"reference": ref, "status": "scored", "fit": fit, "scores": scores,
                               "reference_switch": switched, "passed": "replay" in scores and passed(scores),
                               "files": {name: digest(folder / f"{name}.png") for name in arrays}}
            main = {key: arrays[key] for key in ("original", "stable", "13", "half", "expected")}
            known = {"ref-before": donor_before, "ref-after": donor_after, "target-before": original}
            if fit_frame is not None:
                known["replay"] = fit_frame
            known["target-edit"] = truth
            boards[f"{target} baselines"] = main
            boards[f"{target} replay"] = known
    finally:
        segmenter.close()
    n_passed = sum(row["passed"] for row in results.values())
    summary = {"models": {"stable": STABLE_SHA, "13": CHECKPOINT}, "strength": STRENGTH,
               "inputs": identities, "geometry": geometry, "exports": receipts, "results": results,
               "render_receipt_sha256": digest(out / "render-receipt.json"),
               "passes": n_passed, "proceed": n_passed >= 2, "product_acceptance": False}
    if boards:
        summary["panel"] = panel(out / "compare.png", boards)
    (out / "results.json").write_text(json.dumps(summary, indent=2, allow_nan=False) + "\n", encoding="utf-8")
    print(f"{len(cases)} cases, {n_passed} passed, {monotonic() - started:.2f}s", flush=True)


if __name__ == "__main__":
    parser = ArgumentParser(description=__doc__)
    parser.add_argument("source", type=Path)
    parser.add_argument("output", type=Path)
    arguments = parser.parse_args()
    run(arguments.source, arguments.output)
