"""Measure the effect of donor-scene coverage on replaying a published photographic look."""

from argparse import ArgumentParser
import json
from pathlib import Path
from shutil import copyfile
from time import monotonic

import numpy as np
from PIL import Image
from scipy.spatial import cKDTree
import torch

from probe_aligned_cubic_pilot import cubic_mapping, learn
from probe_commons_authored_portrait_replay import LUMA, admit, pixels
from probe_gros_local_editor_channel import serving
from probe_reference_relative_cast import digest
from probe_target_mirror_chroma import panel
from probe_warmth_development_workbench import (
    CHECKPOINT, STABLE_SHA, STRENGTH, Case, Picture, export_cases, read_export,
    record_routes, research13, stable,
)
from reference_color_app.lut import apply_mapping
from spatial_render import finish_spatial


FIGURE_SHA = "6709d9b3b84276db2ebd265400e23f29ec3bf17719426ac4cbce6ac08fcf1611"
ROWS = dict(flowers=152, street=277, hills=402, fabric=527, portrait=652)
COLUMNS = dict(original=0, warm=750, cool=995)
DONORS = dict(portrait="street", street="hills", hills="portrait")
LOOKS = {"warm": "S024", "cool": "S036"}
TRAIN_SAMPLES = 8192


def prepare(figure, folder):
    if digest(figure) != FIGURE_SHA:
        raise ValueError("Unexpected published figure")
    folder.mkdir()
    result = {}
    with Image.open(figure) as sheet:
        if sheet.size != (1971, 812) or sheet.mode != "RGB":
            raise ValueError("Unexpected publisher figure layout")
        for name, y in ROWS.items():
            images = {}
            for role, x in COLUMNS.items():
                path = folder / f"{name}-{role}.png"
                image = sheet.crop((x+2, y+2, x+238, y+119))
                image.save(path)
                images[role] = Picture(path, digest(path))
            result[name] = images
    return result


def checker(shape):
    yy, xx = np.indices(shape[:2])
    return (xx//16 + yy//16) % 2 == 0


def training_points(family, state, count):
    before, after = family["original"], family[state]
    train = checker(before.shape)
    source, target = before[train], after[train]
    if len(source) < count:
        raise ValueError("Insufficient training pixels")
    choose = np.linspace(0, len(source)-1, count, dtype=np.int64)
    return source[choose], target[choose]


def fit(donors, images, state):
    count = TRAIN_SAMPLES // len(donors)
    samples = [training_points(images[donor], state, count) for donor in donors]
    source, target = [np.concatenate(collection) for collection in zip(*samples, strict=True)]
    weights = learn(source, target, np.ones(len(source), dtype=bool))
    detail = {"donors": list(donors), "training_pixels": len(source),
              "effective_channel_counts": np.sum((target > 2) & (target < 253), axis=0).tolist(),
              "holdout": {}, "accepted": False}
    if weights is None:
        return None, detail, source
    mapping = cubic_mapping(weights)
    for donor in donors:
        before, after = images[donor]["original"], images[donor][state]
        holdout = ~checker(before.shape)
        observed = apply_mapping(before, mapping, 1)
        error = np.abs(observed.astype(np.int16) - after)[holdout]
        detail["holdout"][donor] = {"mae": float(error.mean()), "p95": float(np.quantile(error, .95))}
    detail["accepted"] = all(row["mae"] <= 3 for row in detail["holdout"].values())
    return mapping if detail["accepted"] else None, detail, source


def get_areas(name, original):
    luminance = original @ LUMA
    spread = np.ptp(original, axis=-1)
    areas = {"whole": np.ones(luminance.shape, dtype=bool), "neutral": (spread <= 22) & (luminance >= 65),
             "pale": (spread <= 22) & (luminance >= 140) & (luminance <= 245)}
    if name == "portrait":
        boxes = {"left_face": ((60,53,73,64),(87,51,98,60)),
                 "right_face": ((120,68,133,80),(146,71,154,82))}
        for label, bounds in boxes.items():
            mask = np.zeros(luminance.shape, dtype=bool)
            for x0, y0, x1, y1 in bounds:
                mask[y0:y1, x0:x1] = True
            areas[label] = mask
    return areas


def measure(frame, original, truth, mask, before=None):
    count = int(mask.sum())
    if count < 64:
        return {"pixels": count, "available": False}
    start, end, mid = (photo[mask].astype(np.int32) for photo in (original, truth, frame))
    if before is None:
        before = original
    baseline = before[mask].astype(np.int32)
    change, goal = mid - baseline, end - start
    error = change - goal
    magnitude = float(np.abs(goal).mean())
    clipped = ((mid == 0) | (mid == 255)) & ((baseline > 0) & (baseline < 255))
    return {"pixels": count, "available": True, "mae": float(np.abs(error).mean()),
            "expected_change": magnitude, "luma": float(np.median(change @ LUMA)),
            "luma_error": float(np.abs(error @ LUMA).mean()),
            "red_minus_blue": float(np.median(change[:,0]-change[:,2])),
            "projection": float(np.sum(change * goal) / np.sum(goal * goal)) if magnitude >= 1 else None,
            "new_endpoints": float(clipped.mean())}


def pass_gate(scores):
    if "pooled" not in scores or "single" not in scores:
        return False
    pooled = scores["pooled"]
    for area, row in pooled.items():
        if not row["available"] or (row["projection"] is not None and not .75 <= row["projection"] <= 1.25):
            return False
        for method in ("stable", "13", "half", "single"):
            other = scores[method][area]["mae"]
            if area == "whole":
                if row["mae"] > min(3, .95 * other, other - .25):
                    return False
            elif other <= 3 and row["mae"] > other + .1:
                return False
    return True


def coverage(train, target):
    distance, _ = cKDTree(train).query(target.reshape(-1,3))
    return {"median_rgb_distance": float(np.median(distance)), "p95_rgb_distance": float(np.quantile(distance,.95)),
            "fraction_over_12": float((distance > 12).mean())}, (distance <= 12).reshape(target.shape[:2])


def export(photos, out):
    cases = {target: Case(photos[target]["original"], photos[donor], {})
             for target, donor in DONORS.items()}
    receipts = {}
    for label, factory in (("stable", stable), ("13", research13)):
        with serving(factory(out / label)) as server:
            receipts[label] = export_cases(server, out / label, cases)
        record_routes(out / label, receipts[label])
    return receipts


def run(figure, out):
    started = monotonic()
    torch.set_num_threads(4)
    out.mkdir()
    for license_name in ("LicenseAdobe.txt", "LicenseAdobeMIT.txt", "figure-attribution.txt"):
        copyfile(figure.parent / license_name, out / license_name)
    photos = prepare(figure, out / "input")
    receipts = export(photos, out)
    runs, geometry, supported = {}, {}, {}
    for target, baseline in DONORS.items():
        original = pixels(photos[target]["original"])
        for state in LOOKS:
            name = f"{target}-{state}"
            runs[name], supported[name] = {}, {}
            sources = tuple(k for k in ROWS if k != target)
            images = {}
            for donor in sources:
                images[donor] = {role: pixels(photos[donor][role]) for role in ("original", state)}
                geometry[f"{donor}-{state}"], _ = admit(images[donor]["original"], images[donor][state])
            for label, donors in (("single", (baseline,)), ("pooled", sources)):
                if not all(geometry[f"{donor}-{state}"]["same_coordinates"]
                           and max(map(abs, geometry[f"{donor}-{state}"]["shift"])) <= 1 for donor in donors):
                    runs[name][label] = {"accepted": False, "reason": "donor_geometry"}
                    continue
                transform, detail, training = fit(donors, images, state)
                detail["coverage"], supported[name][label] = coverage(training, original)
                runs[name][label] = detail
                if transform is not None:
                    path = out / f"{name}-{label}.png"
                    Image.fromarray(finish_spatial(original, apply_mapping(original, transform, 1), STRENGTH)).save(path)
                    detail["sha256"] = digest(path)
    (out / "render-receipt.json").write_text(json.dumps({"exports": receipts, "replays": runs}, indent=2) + "\n",
                                            encoding="utf-8")
    scores, boards, outcomes, ref_change, strata = {}, {}, {}, {}, {}
    for target in DONORS:
        original = pixels(photos[target]["original"])
        areas = get_areas(target, original)
        for label, receipt in receipts.items():
            filename = f"identity-{photos[target]['original'].sha256}.png"
            exported = read_export(out / label / filename, receipt["identities"][photos[target]["original"].sha256],
                                   original.shape)
            np.testing.assert_array_equal(original, exported)
        for state in LOOKS:
            name = f"{target}-{state}"
            transformed = pixels(photos[target][state])
            if not admit(original, transformed)[1]:
                outcomes[name] = "target_geometry"
                continue
            truth = finish_spatial(original, transformed, STRENGTH)
            arms = {"original": original}
            ref_change[name] = {}
            for label, receipt in receipts.items():
                arms[label] = read_export(out / label / "cases" / target / f"{state}.png",
                                          receipt["outputs"][target][state]["output"], original.shape)
                before = read_export(out / label / "cases" / target / "original.png",
                                     receipt["outputs"][target]["original"]["output"], original.shape)
                ref_change[name][label] = {area: measure(arms[label], original, truth, mask, before=before)
                                           for area, mask in areas.items()}
            arms["half"] = finish_spatial(original, arms["13"], .5)
            for label, detail in runs[name].items():
                if detail["accepted"]:
                    arms[label] = read_export(out / f"{name}-{label}.png", detail["sha256"], original.shape)
            arms["truth"] = truth
            scores[name] = {label: {area: measure(frame, original, truth, mask)
                                    for area, mask in areas.items()} for label, frame in arms.items()}
            outcomes[name] = pass_gate(scores[name])
            if "single" in arms and "pooled" in arms:
                single, pooled = (supported[name][label] for label in ("single", "pooled"))
                strata[name] = {}
                masks = {"shared": single & pooled, "new": ~single & pooled,
                         "lost": single & ~pooled, "unsupported": ~single & ~pooled}
                for region, mask in masks.items():
                    strata[name][region] = {label: measure(arms[label], original, truth, mask)
                                            for label in ("single", "pooled")}
            folder = out / name
            folder.mkdir()
            for label, frame in arms.items():
                Image.fromarray(frame).save(folder / f"{label}.png")
            np.savez_compressed(folder / "regions.npz", **areas)
            boards[name + " workbenches"] = {k: arms[k] for k in ("original","stable","13","half","truth")}
            boards[name + " known edit"] = {**{k: arms[k] for k in ("original","single","pooled") if k in arms},
                                            "truth":truth}
    warm_pass = [name for name in DONORS if outcomes[f"{name}-warm"] is True]
    report = {"source_sha256": FIGURE_SHA, "checkpoints": {"stable": STABLE_SHA, "13": CHECKPOINT},
              "strength": STRENGTH, "roles": LOOKS, "crops": {name: {role: photo.sha256 for role, photo in slots.items()}
                                                             for name, slots in photos.items()},
              "geometry": geometry, "fits": runs, "scores": scores, "reference_change": ref_change, "coverage_strata": strata, "outcomes": outcomes,
              "proceed": "portrait" in warm_pass and len(warm_pass) >= 2,
              "render_receipt_sha256": digest(out / "render-receipt.json")}
    if boards:
        report["panel_sha256"] = panel(out / "compare.png", boards)
    (out / "results.json").write_text(json.dumps(report, indent=2, allow_nan=False)+"\n", encoding="utf-8")
    print(f"Warm passed {warm_pass} in {monotonic()-started:.2f}s", flush=True)


if __name__ == "__main__":
    parser = ArgumentParser(description=__doc__)
    parser.add_argument("figure", type=Path)
    parser.add_argument("output", type=Path)
    arguments = parser.parse_args()
    run(arguments.figure, arguments.output)
