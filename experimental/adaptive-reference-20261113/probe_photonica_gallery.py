"""Verify two posted same-preset galleries and compare normal two-image exports."""

from argparse import ArgumentParser
from itertools import combinations
import json
from pathlib import Path
from time import monotonic

import cv2
import numpy as np
from PIL import Image
import torch

from probe_ambient6k_portrait_transfer import landmarks
from probe_arri_shared_look import metrics
from probe_fuji_classic_chrome import areas, geometry
from probe_gros_local_editor_channel import serving
from probe_target_mirror_chroma import CHECKPOINT, STRENGTH, checked_json, checked_rgb, digest, panel, save
from probe_warmth_development_workbench import (
    Case, Picture, STABLE_SHA, export_cases, read_export, record_routes, research13, stable,
)
from spatial_render import finish_spatial


PROTOCOL = Path(__file__).with_name("photonica-gallery-protocol.md")
SOURCE_SHA = "962db95546b6c32356238e04bbd77c8b6687ea3947fc14ac290e1fb2da61b680"
SCENES = ("daylight", "backlight", "greens", "night")
PRESENT = ("original", "everyday", "road-trip")
PORTRAITS = SCENES[:2]
DIRECTIONS = tuple((target, reference) for target in PORTRAITS for reference in SCENES if target != reference)
DIRECTIONS += (("greens", "daylight"), ("night", "backlight"))
NONPORTRAIT_DIRECTIONS = (("greens", "night"), ("night", "greens"))


def json_to(path, data):
    path.write_bytes((json.dumps(data, indent=2, sort_keys=True, allow_nan=False) + "\n").encode())


def intake(source, out, reuse):
    originals = checked_json(source / "originals.json", SOURCE_SHA)
    root = out / "inputs"
    root.mkdir(exist_ok=reuse)
    frames, photos, details = {}, {}, {}
    for scene in SCENES:
        frames[scene], photos[scene], details[scene] = {}, {}, {}
        for state in PRESENT:
            key = f"{scene}-{state}"
            record = originals[key]
            raw = source / f"{key}.webp"
            if raw.stat().st_size != record["bytes"]:
                raise ValueError(f"Unexpected published media size: {key}")
            with Image.open(raw) as image:
                if image.format != "WEBP" or image.size != (960, 1200) or image.mode != "RGB" or image.n_frames != 1:
                    raise ValueError(f"Unexpected published image format: {key}")
                profile = bool(image.info.get("icc_profile"))
            frame = checked_rgb(raw, record["sha256"])
            path = root / f"{key}.png"
            frames[scene][state] = frame
            if reuse:
                sha = digest(path)
                np.testing.assert_array_equal(checked_rgb(path, sha), frame)
            else:
                sha = save(path, frame)
            photos[scene][state] = Picture(path, sha)
            details[scene][state] = {"sha256": record["sha256"], "bytes": record["bytes"], "icc": profile,
                                     "normalized_png": photos[scene][state].sha256}
    return frames, photos, details


def alignment(frames):
    report, negatives = {}, {}
    for scene, pictures in frames.items():
        original = pictures["original"]
        stages = {name: {"geometry": geometry({"off": original, "on": pictures[name]}),
                         "landmarks": landmarks(original, pictures[name])} for name in PRESENT[1:]}
        report[scene] = {"versions": stages,
                         "primary": all(item["geometry"]["passed"] for item in stages.values()),
                         "exploratory": all(item["landmarks"]["passed"] for item in stages.values())}
    for first, second in combinations(SCENES, 2):
        a, b = (frames[name]["original"] for name in (first, second))
        negatives[f"{first}/{second}"] = landmarks(a, b)
    return report, negatives


def grade(original, truth, unedited, result, regions):
    summary = {}
    for label, mask in regions.items():
        pixels = int(mask.sum())
        if pixels < 64:
            summary[label] = {"available": False, "pixels": pixels, "passed": False}
            continue
        row = metrics(original, truth, unedited, result, mask)
        response_required = row["original_matches_authored_mae"] > 1
        row["passed"] = (max(row[name] for name in ("off_matches_original_mae", "on_matches_authored_mae", "response_mae")) <= 3
                         and (not response_required or (row["projection"] is not None and .75 <= row["projection"] <= 1.25)))
        summary[label] = {**row, "available": True, "pixels": pixels, "response_required": response_required}
    return {"areas": summary, "passed": all(row["passed"] for row in summary.values())}


def actual(out, name, original, receipt):
    identity = receipt["targets"][name]
    repeat = read_export(out / f"identity-{identity}.png", receipt["identities"][identity], original.shape)
    np.testing.assert_array_equal(repeat, original)
    folders = out / "cases" / name
    return {role: read_export(folders / f"{role}.png", row["output"], original.shape)
            for role, row in receipt["outputs"][name].items()}


def cases_for(registered, photos, trustworthy_landmarks, diagnostic, reverse):
    planned = DIRECTIONS + NONPORTRAIT_DIRECTIONS if diagnostic else DIRECTIONS
    categories, cases = {}, {}
    for target, donor in sorted(planned, reverse=reverse):
        name = f"{target}-from-{donor}"
        pair = (registered[target], registered[donor])
        both_geometric = all(row["primary"] for row in pair)
        both_landmark = trustworthy_landmarks and all(row["exploratory"] for row in pair)
        if diagnostic and (target, donor) in NONPORTRAIT_DIRECTIONS:
            gate = "diagnostic-shared" if both_geometric and both_landmark else "unqualified"
            styles = PRESENT[1:]
        elif diagnostic:
            common_everyday = all(row["versions"]["everyday"]["geometry"]["passed"] for row in pair)
            gate = "diagnostic-everyday" if common_everyday else "unqualified"
            styles = ("everyday",)
        else:
            gate = "main" if both_geometric else "exploratory" if both_landmark else "unqualified"
            styles = PRESENT[1:]
        categories[name] = gate
        if gate != "unqualified":
            references = {role: photos[donor][role] for role in ("original", *styles)}
            cases[name] = Case(photos[target]["original"], references, {})
    return categories, cases


def run(source, out, reverse, diagnostic, score_only):
    start = monotonic()
    torch.set_num_threads(2)
    cv2.setNumThreads(2)
    out.mkdir(exist_ok=score_only)
    if (out / "results.json").exists():
        raise FileExistsError("Gallery results already exist")
    frames, photos, details = intake(source, out, score_only)
    registered, negatives = alignment(frames)
    trustworthy_landmarks = not any(item["passed"] for item in negatives.values())
    categories, cases = cases_for(registered, photos, trustworthy_landmarks, diagnostic, reverse)
    admission = {"alignment": registered, "negative_landmarks": negatives,
                 "directions": categories, "trustworthy_landmarks": trustworthy_landmarks}
    if score_only:
        if json.loads((out / "admission.json").read_bytes()) != admission:
            raise ValueError("Admission changed before resuming scoring")
        receipts = json.loads((out / "exports.json").read_bytes())
        if set(receipts) != {"1.3", "13"} or any(set(row["outputs"]) != cases.keys() for row in receipts.values()):
            raise ValueError("Exported cases did not match the frozen selection")
        for case, specification in cases.items():
            for row in receipts.values():
                expected = {role: photo.sha256 for role, photo in specification.references.items()}
                observed = {role: item["reference"] for role, item in row["outputs"][case].items()}
                if row["targets"][case] != specification.target.sha256 or observed != expected:
                    raise ValueError("Export has different declared inputs")
    else:
        json_to(out / "admission.json", admission)
        receipts = {}
    if cases and not score_only:
        for version, factory in (("1.3", stable), ("13", research13)):
            root = out / version
            root.mkdir()
            with serving(factory(root)) as server:
                receipts[version] = export_cases(server, root, cases)
            record_routes(root, receipts[version])
    if not score_only:
        json_to(out / "exports.json", receipts)
    prepared_masks, masks_dir = {}, out / "regions"
    masks_dir.mkdir(exist_ok=score_only)
    for target in sorted({name.split("-from-")[0] for name in cases}):
        prepared_masks[target] = areas(frames[target]["original"], "portrait" if target in PORTRAITS else target)
        for area, mask in prepared_masks[target].items():
            Image.fromarray(mask).save(masks_dir / f"{target}-{area}.png")
    groups, boards = {}, {}
    for name in sorted(cases):
        target, donor = name.split("-from-")
        original = frames[target]["original"]
        comparisons = {version: actual(out / version, name, original, receipt) for version, receipt in receipts.items()}
        comparisons["half"] = {role: finish_spatial(original, frame, .5) for role, frame in comparisons["13"].items()}
        groups[name] = {"status": categories[name], "presets": {}}
        for style in PRESENT[1:]:
            if style not in comparisons["13"]:
                continue
            truth = finish_spatial(original, frames[target][style], STRENGTH)
            groups[name]["presets"][style] = {version: grade(original, truth, photoset["original"], photoset[style],
                                                            prepared_masks[target])
                                             for version, photoset in comparisons.items()}
            boards[f"{name} {style}"] = {"ref": frames[donor][style], "target": original,
                                        "1.3": comparisons["1.3"][style], "13": comparisons["13"][style], "author": truth}
    json_to(out / "results.json", {"groups": groups, "admission": digest(out / "admission.json"),
                                   "receipt": digest(out / "exports.json"), "strength": STRENGTH,
                                   "source_receipt": SOURCE_SHA, "source_files": details,
                                   "checkpoint": CHECKPOINT, "stable": STABLE_SHA,
                                   "driver": digest(Path(__file__)), "protocol": digest(PROTOCOL), "diagnostic": diagnostic,
                                   "panel": panel(out / "compare.png", boards) if boards else None})
    elapsed = monotonic() - start
    if elapsed > 240:
        raise TimeoutError(f"Exceeded gallery comparison budget: {elapsed:.2f}s")
    print(f"{categories}; elapsed={elapsed:.2f}s", flush=True)


if __name__ == "__main__":
    cli = ArgumentParser(description=__doc__)
    cli.add_argument("source", type=Path)
    cli.add_argument("out", type=Path)
    cli.add_argument("--reverse", action="store_true")
    cli.add_argument("--diagnostic", action="store_true")
    cli.add_argument("--score-only", action="store_true")
    args = cli.parse_args()
    run(args.source, args.out, args.reverse, args.diagnostic, args.score_only)
