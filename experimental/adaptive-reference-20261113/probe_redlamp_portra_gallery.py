"""Compare normal YingSe exports on a reproducible Redlamp before/after gallery."""

from argparse import ArgumentParser
from itertools import combinations, permutations
from pathlib import Path
from time import monotonic

import cv2
import numpy as np
from PIL import Image
import torch

from probe_ambient6k_portrait_transfer import landmarks
from probe_fuji_classic_chrome import areas, geometry
from probe_gros_local_editor_channel import serving
from probe_photonica_gallery import actual, grade, json_to
from probe_target_mirror_chroma import CHECKPOINT, STRENGTH, digest, panel, save
from probe_warmth_development_workbench import Case, Picture, STABLE_SHA, export_cases, record_routes, research13, stable
from spatial_render import finish_spatial


SOURCE_NAME = "look-portra-400.jpg"
SOURCE_REVISION = "dfcd8f54f2ab6be0ec7b0b4e164ab6e740fc4b90"
SOURCE_BLOB = "cbec2684c7625839865db0a60287c2fec34e1e7b"
SOURCE_SHA = "b3edb7fdd4dc4e0a62fdce632a1762e05f14de1253b2d591b538884360460c7b"
SCENES = ("landscape", "flowers", "night_street")
STATES = ("off", "on")
PROTOCOL = Path(__file__).with_name("redlamp-portra-gallery-protocol.md")


def crops(source, legacy_grid):
    if source.stat().st_size != 324_691 or digest(source) != SOURCE_SHA:
        raise ValueError("The published Redlamp sheet does not match its fixed identity")
    with Image.open(source) as image:
        if (image.format != "JPEG" or image.size != (1272, 566) or image.mode != "RGB"
                or image.info.get("icc_profile") or image.getexif().get(274, 1) != 1
                or image.getexif().get_ifd(34665).get(40961) != 1):
            raise ValueError("Unexpected sheet storage or colorspace")
        canvas = np.asarray(image)
    step, rows, width, height = (424, (6, 291), 412, 269) if legacy_grid else (426, (6, 292), 408, 268)
    frames = {}
    for index, scene in enumerate(SCENES):
        start = index * step + 6
        frames[scene] = {state: canvas[row:row + height, start:start + width].copy()
                         for state, row in zip(STATES, rows, strict=True)}
    return frames


def register(frames):
    admission = {}
    for scene, pair in frames.items():
        layouts = geometry(pair)
        spread = landmarks(pair["off"], pair["on"])
        admission[scene] = {"geometry": layouts, "landmarks": spread,
                            "qualified": layouts["passed"] and spread["passed"]}
    mismatches = {f"{a}/{b}": landmarks(frames[a]["off"], frames[b]["off"])
                  for a, b in combinations(SCENES, 2)}
    if any(result["passed"] for result in mismatches.values()):
        raise ValueError("Cross-scene mismatch control was accepted")
    return admission, mismatches


def run(source, out, reverse, legacy_grid):
    start = monotonic()
    cv2.setNumThreads(2)
    torch.set_num_threads(2)
    frames = crops(source, legacy_grid)
    admission, mismatches = register(frames)
    out.mkdir()
    (out / "inputs").mkdir()
    photos = {}
    for scene, pair in frames.items():
        photos[scene] = {}
        for state, frame in pair.items():
            path = out / "inputs" / f"{scene}-{state}.png"
            photos[scene][state] = Picture(path, save(path, frame))
    planned = sorted(permutations(SCENES, 2), reverse=reverse)
    cases, rejected = {}, {}
    for target, donor in planned:
        name = f"{target}-from-{donor}"
        if not (admission[target]["qualified"] and admission[donor]["qualified"]):
            rejected[name] = [scene for scene in (target, donor) if not admission[scene]["qualified"]]
            continue
        cases[name] = Case(photos[target]["off"], photos[donor], {})
    json_to(out / "admission.json", {"source_pairs": admission, "mismatch_controls": mismatches,
                                    "rejected_directions": rejected})
    receipts = {}
    for version, factory in (("1.3", stable), ("13", research13)):
        if not cases:
            break
        root = out / version
        root.mkdir()
        with serving(factory(root)) as server:
            receipts[version] = export_cases(server, root, cases)
        record_routes(root, receipts[version])
        for name, case in cases.items():
            exported = receipts[version]["outputs"][name]
            frames_by_role = {role: row["reference"] for role, row in exported.items()}
            expected = {role: picture.sha256 for role, picture in case.references.items()}
            if frames_by_role != expected or receipts[version]["targets"][name] != case.target.sha256:
                raise ValueError(f"Unexpected export inputs: {version}/{name}")
    json_to(out / "exports.json", receipts)

    results, boards = {}, {}
    regions = {name: areas(pair["off"], name) for name, pair in frames.items()}
    for name in sorted(cases):
        target, donor = name.split("-from-")
        original = frames[target]["off"]
        want = finish_spatial(original, frames[target]["on"], STRENGTH)
        outputs = {version: actual(out / version, name, original, receipt)
                   for version, receipt in receipts.items()}
        outputs["13 half"] = {mode: finish_spatial(original, frame, .5) for mode, frame in outputs["13"].items()}
        folder = out / "review" / name
        folder.mkdir(parents=True)
        derived = {"expected": save(folder / "expected.png", want)}
        for state, image in outputs["13 half"].items():
            derived[f"13_half/{state}"] = save(folder / f"13-half-{state}.png", image)
        results[name] = {"target": target, "reference": donor, "derived_sha256": derived,
                         "scores": {version: grade(original, want, rows["off"], rows["on"], regions[target])
                                    for version, rows in outputs.items()}}
        for state in STATES:
            boards[f"{name} {state}"] = {"reference": frames[donor][state], "target": original,
                                         **{version: rows[state] for version, rows in outputs.items()},
                                         "expected": original if state == "off" else want}
    json_to(out / "results.json", {"source_revision": SOURCE_REVISION, "source_name": SOURCE_NAME,
                                   "source_sha256": SOURCE_SHA, "source_git_blob": SOURCE_BLOB, "layout": "first_estimate" if legacy_grid else "author",
                                   "admission_sha256": digest(out / "admission.json"),
                                   "prepared": {scene: {role: picture.sha256 for role, picture in pair.items()}
                                                for scene, pair in photos.items()},
                                   "strength": STRENGTH, "checkpoint": CHECKPOINT, "stable": STABLE_SHA,
                                   "protocol": digest(PROTOCOL), "driver": digest(Path(__file__)),
                                   "groups": results, "panel": panel(out / "compare.png", boards) if boards else None})
    elapsed = monotonic() - start
    if elapsed > 180:
        raise TimeoutError(f"Exceeded the frozen budget: {elapsed:.2f} s")
    print({key: value["qualified"] for key, value in admission.items()}, len(results),
          f"{elapsed:.2f}s", flush=True)


if __name__ == "__main__":
    parser = ArgumentParser(description=__doc__)
    parser.add_argument("source", type=Path)
    parser.add_argument("out", type=Path)
    parser.add_argument("--reverse", action="store_true")
    parser.add_argument("--legacy-grid", action="store_true")
    args = parser.parse_args()
    run(args.source.absolute(), args.out.absolute(), args.reverse, args.legacy_grid)
