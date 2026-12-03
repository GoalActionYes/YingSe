"""Measure cross-scene portrait export drift with fixed-scene Ambient6K lighting pairs."""

from argparse import ArgumentParser
import json
from pathlib import Path
from time import monotonic

import cv2
import numpy as np
from PIL import Image
import torch

from probe_commons_softbox_crossed import EXPORT_SHA, MODELS, PRIOR_SHA
from probe_fuji_classic_chrome import areas, geometry
from probe_gros_local_editor_channel import serving
from probe_target_mirror_chroma import STRENGTH, checked_json, checked_rgb, digest, json_to, panel, save
from probe_warmth_development_workbench import Case, Picture, export_cases, read_export, research13, stable
from spatial_render import finish_spatial


PROTOCOL = Path(__file__).with_name("ambient6k-portrait-transfer-protocol.md")
LANDMARK_PROTOCOL = Path(__file__).with_name("ambient6k-landmark-protocol.md")
INDICES = (0, 9, 19, 29, 39, 49)
TARGETS = ("0001", "0360", "0480")
LIMIT = 3.0


def matching(before, after):
    if before.shape != after.shape:
        return {"passed": False, "different_shape": True}
    return geometry({"off": before, "on": after})


def landmarks(before, after):
    if before.shape != after.shape:
        return {"passed": False, "different_shape": True}
    if np.array_equal(before, after):
        return {"passed": True, "exact": True}
    sift = cv2.SIFT_create(nfeatures=3000)
    lhs, lhs_descriptors = sift.detectAndCompute(cv2.cvtColor(before, cv2.COLOR_RGB2GRAY), None)
    rhs, rhs_descriptors = sift.detectAndCompute(cv2.cvtColor(after, cv2.COLOR_RGB2GRAY), None)
    if min(len(lhs), len(rhs)) < 2:
        return {"passed": False, "matches": 0}
    matcher = cv2.BFMatcher()

    def unambiguous(left, right):
        return {pair[0].queryIdx: pair[0].trainIdx for pair in matcher.knnMatch(left, right, k=2)
                if len(pair) == 2 and pair[0].distance < .75 * pair[1].distance}

    forward = unambiguous(lhs_descriptors, rhs_descriptors)
    backward = unambiguous(rhs_descriptors, lhs_descriptors)
    mutual = [(i, j) for i, j in forward.items() if backward.get(j) == i]
    if not mutual:
        return {"passed": False, "matches": 0}
    origin = np.array([lhs[i].pt for i, _ in mutual])
    counterpart = np.array([rhs[j].pt for _, j in mutual])
    distances = np.linalg.norm(origin - counterpart, axis=1)
    p90 = float(np.quantile(distances, .90))
    h, w = before.shape[:2]
    quadrants = (origin[:, 0] >= w / 2).astype(int) + 2 * (origin[:, 1] >= h / 2)
    coverage = np.bincount(quadrants[distances <= 1.0], minlength=4).tolist()
    return {"passed": len(mutual) >= 48 and p90 <= 1.0 and min(coverage) >= 8,
            "matches": len(mutual), "p90_px": p90, "close_per_quadrant": coverage}


def sources(source, receipt, align):
    images, pictures, audit = {}, {}, {}
    for index in INDICES:
        row = audit[str(index)] = {}
        files = {role: f"{index}_{suffix}.png" for role, suffix in (("studio", "gt"), ("ambient", "in"))}
        if any("failure" in receipt[name] for name in files.values()):
            row["reason"] = "download"
            continue
        frames, pairs = {}, {}
        for role, name in files.items():
            file, meta = source / name, receipt[name]
            if meta["bytes"] > 3_000_000 or file.stat().st_size != meta["bytes"] or digest(file) != meta["sha256"]:
                raise ValueError(f"Changed original {name}")
            with Image.open(file) as image:
                if image.mode != "RGB" or image.format != "PNG" or list(image.size) != meta["shape"]:
                    raise ValueError(f"Unexpected RGB PNG {name}")
                frames[role] = np.asarray(image)
            pairs[role] = Picture(file, meta["sha256"])
        studio, ambient = frames["studio"], frames["ambient"]
        row["geometry"] = align(studio, ambient)
        if studio.shape == ambient.shape:
            row["source_change_rgb8"] = rgb_mae(studio, ambient)
        if not row["geometry"]["passed"]:
            row["reason"] = "alignment"
            continue
        duplicate = next((other for other, previous in images.items()
                          if align(previous["studio"], studio)["passed"]), None)
        if duplicate is not None:
            row["reason"], row["duplicate_of"] = "duplicate scene", duplicate
            continue
        row["reason"] = "admitted"
        images[str(index)], pictures[str(index)] = frames, pairs
    return images, pictures, audit


def rgb_mae(before, after):
    return float(np.abs(np.subtract(before, after, dtype=np.int16)).mean())


def measure(before, after, photo, expected, mask):
    base, lit = before[mask], after[mask]
    original, style = photo[mask], expected[mask]
    change = np.subtract(lit, base, dtype=np.float64)
    desired = np.subtract(style, original, dtype=np.float64)
    energy = float(np.square(desired).sum())
    projection = float((desired * change).sum() / energy) if energy else None
    residual = change - projection * desired if projection is not None else change
    return {"studio_drift": rgb_mae(base, original), "ambient_drift": rgb_mae(lit, original),
            "switch_drift": float(np.abs(change).mean()), "style_projection": projection,
            "off_style_direction_residual": float(np.abs(residual).mean())}


def evaluate(out, references, cases, renders, archive, previous, exports):
    output = {}
    for target, case in sorted(cases.items()):
        identity = case.target.sha256
        photo = checked_rgb(case.target.path, identity)
        entry = previous["results"][target]["scores"]
        expected = read_export(archive / f"{target}-expected-80.png", entry["expected_80_sha256"], photo.shape)
        old_hash = exports["13"]["outputs"][target]["on"]["output"]
        old = read_export(archive / "13/cases" / target / "on.png", old_hash, photo.shape)
        masks = areas(photo, "portrait")
        if any(int(mask.sum()) < 128 or int(mask.sum()) != previous["pair_registration"][target]["mask_pixels"][zone]
               for zone, mask in masks.items()):
            raise ValueError(f"Prior portrait measurement areas changed for {target}")
        images = {}
        for version, receipt in renders.items():
            ident = read_export(out / version / f"identity-{identity}.png", receipt["identities"][identity], photo.shape)
            np.testing.assert_array_equal(ident, photo)
            images[version] = {
                role: read_export(out / version / "cases" / target / f"{role}.png", row["output"], photo.shape)
                for role, row in receipt["outputs"][target].items()
            }
        images["13 half"] = {role: finish_spatial(photo, rgb, .5) for role, rgb in images["13"].items()}
        results = {}
        for index, photos in references.items():
            values = {version: {zone: measure(mapped[f"{index}-studio"], mapped[f"{index}-ambient"], photo, expected, mask)
                                for zone, mask in masks.items()} for version, mapped in images.items()}
            half = {role: save(out / f"{target}-{index}-{role}-half.png", images["13 half"][f"{index}-{role}"])
                    for role in photos}
            board_rows = {role: {"reference": ref, "original": photo, "1.3": images["1.3"][f"{index}-{role}"],
                                 "13": images["13"][f"{index}-{role}"],
                                 "13 half": images["13 half"][f"{index}-{role}"]} for role, ref in photos.items()}
            board_rows["author edit control"] = {"original": photo, "13": old, "expected 80%": expected}
            board = panel(out / f"{target}-{index}-compare.png", board_rows)
            results[index] = {"scores": values, "half": half, "panel": board}
        output[target] = {"capture": results, "authored_joint_passed": {version: entry[version]["joint_passed"]
                         for version in images}}
    return output


def run(base, source, out, reverse, use_landmarks):
    start = monotonic()
    torch.set_num_threads(2)
    archive = base / "ai-flash-portrait-a"
    previous = checked_json(archive / "results.json", PRIOR_SHA)
    exports = checked_json(archive / "exports.json", EXPORT_SHA)
    if previous["checkpoint_sha256"] != MODELS or previous["strength"] != STRENGTH:
        raise ValueError("Prior model and strength differ")
    receipt_file = source / "source.json"
    receipt = json.loads(receipt_file.read_bytes())
    if tuple(receipt["indices"]) != INDICES or digest(source / "scenes.json") != receipt["scene_metadata_sha256"]:
        raise ValueError("Source manifest does not match the frozen sample")
    cv2.setNumThreads(2)
    photos, pictures, audit = sources(source, receipt["files"], landmarks if use_landmarks else matching)
    out.mkdir(parents=True)
    print("geometry", {i: row["reason"] for i, row in audit.items()}, flush=True)
    cases = {}
    if pictures:
        references = {f"{index}-{role}": pictures[index][role]
                      for index in sorted(pictures, key=int, reverse=reverse) for role in ("studio", "ambient")}
        for target in sorted(TARGETS, reverse=reverse):
            original = Picture(archive / "inputs" / f"{target}-off.png", exports["13"]["targets"][target])
            cases[target] = Case(original, references, {})
    renders, results = {}, {}
    if cases:
        for version, factory in (("1.3", stable), ("13", research13)):
            env = out / version
            env.mkdir()
            with serving(factory(env)) as server:
                renders[version] = export_cases(server, env, cases)
        json_to(out / "exports.json", renders)
        results = evaluate(out, photos, cases, renders, archive, previous, exports)
    admitted = list(photos)
    matched = [index for index in admitted if sum(
        all(row["capture"][index]["scores"]["13"][zone]["switch_drift"] > LIMIT
            for zone in ("bright_neutral", "face_skin")) for row in results.values()) >= 2]
    json_to(out / "results.json", {
        "protocol": digest(LANDMARK_PROTOCOL if use_landmarks else PROTOCOL),
        "driver": digest(Path(__file__)), "source_manifest": digest(receipt_file),
        "geometry_mode": "landmarks" if use_landmarks else "full_gradient",
        "models": MODELS, "strength": STRENGTH, "source_audit": audit, "admitted": admitted,
        "qualifying_drift_scenes": matched, "development_control_passed": len(matched) >= 2,
        "exports": 2 * len(photos) * len(cases) * len(renders), "targets": results,
    })
    if monotonic() - start > 360:
        raise TimeoutError("Two workbenches exceeded the experiment budget")
    print("admitted", admitted, "qualifying drift", matched, f"{monotonic() - start:.2f}s", flush=True)


if __name__ == "__main__":
    parser = ArgumentParser(description=__doc__)
    parser.add_argument("base", type=Path)
    parser.add_argument("source", type=Path)
    parser.add_argument("out", type=Path)
    parser.add_argument("--reverse", action="store_true")
    parser.add_argument("--landmarks", action="store_true")
    args = parser.parse_args()
    run(args.base.absolute(), args.source.absolute(), args.out.absolute(), args.reverse, args.landmarks)
