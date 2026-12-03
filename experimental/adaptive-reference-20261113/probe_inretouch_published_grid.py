"""Compare workbench exports and known-edit replay on INRetouch Figure 2."""

from argparse import ArgumentParser
import json
from pathlib import Path
from shutil import copyfile
from time import monotonic

import numpy as np
from PIL import Image
import torch

from probe_commons_authored_portrait_replay import admit, pixels
from probe_gros_local_editor_channel import serving
from probe_lutbench_shared_look_coverage import fit, get_areas, measure
from probe_target_mirror_chroma import digest, json_to, panel
from probe_warmth_development_workbench import (
    CHECKPOINT, STABLE_SHA, STRENGTH, Case, Picture, export_cases, read_export,
    record_routes, research13, stable,
)
from reference_color_app.lut import apply_mapping
from spatial_render import finish_spatial


DONORS = {"portrait": "snow", "snow": "portrait"}
STYLES = tuple(f"preset{number}" for number in range(1, 6))
STATES = ("natural", *STYLES)
CHEEKS = {"near_cheek": (313, 258, 344, 284), "far_cheek": (436, 267, 444, 283)}
LICENSES = ("LicenseAdobe.txt", "LicenseAdobeMIT.txt", "figure-attribution.txt")


def intake(source, output):
    rows = json.loads((source / "sources.json").read_text(encoding="utf-8-sig"))
    expected = {f"{name}-{state}.jpg" for name in DONORS for state in STATES}
    if len(rows) != len(expected) or {row["file"] for row in rows} != expected:
        raise ValueError("Expected the complete Figure 2 source manifest")
    if sum(row["length"] for row in rows) > 8 * 1024 * 1024:
        raise ValueError("Source manifest exceeds the download budget")
    for name in LICENSES:
        copyfile(source / name, output / name)
    folder = output / "input"
    folder.mkdir()
    images = {name: {} for name in DONORS}
    for row in sorted(rows, key=lambda item: item["file"]):
        photo = source / row["file"]
        if photo.stat().st_size != row["length"] or digest(photo) != row["sha256"]:
            raise ValueError(f"Changed source JPEG: {photo.name}")
        name, state = photo.stem.split("-")
        png = folder / f"{photo.stem}.png"
        with Image.open(photo) as image:
            if image.format != "JPEG" or image.mode != "RGB" or image.getexif().get(274, 1) != 1:
                raise ValueError(f"Unexpected published image encoding: {photo.name}")
            profile = image.info.get("icc_profile")
            if profile:
                png_info = {"icc_profile": profile}
            else:
                png_info = {}
            image.save(png, **png_info)
            row["size"] = list(image.size)
            row["icc_embedded"] = bool(profile)
        images[name][state] = Picture(png, digest(png))
    return rows, images


def workbench_exports(images, output):
    cases = {target: Case(images[target]["natural"], images[donor], {})
             for target, donor in DONORS.items()}
    receipts = {}
    for version, factory in (("stable", stable), ("13", research13)):
        root = output / version
        with serving(factory(root)) as server:
            receipts[version] = export_cases(server, root, cases)
        record_routes(root, receipts[version])
    return receipts


def replay(photos, originals, output):
    fits, geometry = {}, {}
    for target, donor in DONORS.items():
        reference = originals[donor]
        for state in STYLES:
            key = f"{target}-{state}"
            changed = pixels(photos[donor][state])
            geometry[f"{donor}-{state}"], aligned = admit(reference, changed)
            if not aligned:
                fits[key] = {"accepted": False, "reason": "reference_geometry"}
                continue
            mapping, detail, _ = fit((donor,), {donor: {"original": reference, state: changed}}, state)
            fits[key] = detail
            if mapping is not None:
                frame = finish_spatial(originals[target], apply_mapping(originals[target], mapping, 1), STRENGTH)
                path = output / f"{key}-known.png"
                Image.fromarray(frame).save(path)
                detail["output"] = digest(path)
    return fits, geometry


def score_areas(name, original):
    # "other" uses the existing whole, neutral and pale masks without its portrait crop.
    areas = get_areas("other", original)
    if name == "portrait":
        if original.shape != (512, 768, 3):
            raise ValueError("Portrait coordinates require its published dimensions")
        for label, (x0, y0, x1, y1) in CHEEKS.items():
            mask = np.zeros(original.shape[:2], dtype=bool)
            mask[y0:y1, x0:x1] = True
            areas[label] = mask
    return areas


def passed(rows, identities):
    if "known" not in rows or not all(identities.values()):
        return False
    for area, detail in rows["known"].items():
        if not detail["available"] or detail["mae"] > 3:
            return False
        projection = detail["projection"]
        if projection is not None and not .75 <= projection <= 1.25:
            return False
        for peer in ("stable", "13", "half"):
            other = rows[peer][area]["mae"]
            if area == "whole" and detail["mae"] > min(.95 * other, other - .25):
                return False
            if area != "whole" and other <= 3 and detail["mae"] > other + .10:
                return False
    return True


def score(photos, originals, receipts, fits, geometry, output):
    scores, flags, identity, boards = {}, {}, {}, {}
    for target in DONORS:
        original = originals[target]
        picture = photos[target]["natural"]
        areas = score_areas(target, original)
        identity[target], exports = {}, {}
        for version, receipt in receipts.items():
            root = output / version
            shape = original.shape
            sha = picture.sha256
            same = read_export(root / f"identity-{sha}.png", receipt["identities"][sha], shape)
            identity[target][version] = bool(np.array_equal(original, same))
            exports[version] = {
                state: read_export(root / "cases" / target / f"{state}.png", row["output"], shape)
                for state, row in receipt["outputs"][target].items()
            }
        for state in STYLES:
            key = f"{target}-{state}"
            own_result = geometry[key]
            if not own_result["same_coordinates"] or max(map(abs, own_result["shift"])) > 1:
                flags[key] = "target_geometry"
                continue
            truth = finish_spatial(original, pixels(photos[target][state]), STRENGTH)
            frames = {version: images[state] for version, images in exports.items()}
            frames["half"] = finish_spatial(original, frames["13"], .5)
            frames["original"] = original
            if fits[key]["accepted"]:
                frames["known"] = read_export(output / f"{key}-known.png", fits[key]["output"], original.shape)
            scores[key] = {
                "absolute": {label: {name: measure(frame, original, truth, mask) for name, mask in areas.items()}
                             for label, frame in frames.items()},
                "changed_reference": {
                    version: {name: measure(images[state], original, truth, mask, before=images["natural"])
                              for name, mask in areas.items()}
                    for version, images in exports.items()
                },
            }
            flags[key] = passed(scores[key]["absolute"], identity[target])
            board = dict(original=original, stable=frames["stable"], research=frames["13"])
            if "known" in frames:
                board["known"] = frames["known"]
            boards[key] = {**board, "published 80%": truth}
            Image.fromarray(truth).save(output / f"{key}-published-80.png")
            Image.fromarray(frames["half"]).save(output / f"{key}-half.png")
        np.savez_compressed(output / f"{target}-areas.npz", **areas)
    return scores, flags, identity, boards


def run(source, output):
    started = monotonic()
    torch.set_num_threads(4)
    output.mkdir()
    sources, photos = intake(source, output)
    originals = {name: pixels(states["natural"]) for name, states in photos.items()}
    receipts = workbench_exports(photos, output)
    fits, geometry = replay(photos, originals, output)
    receipt_path = output / "render-receipt.json"
    json_to(receipt_path, {"workbench": receipts, "offline": fits})
    scores, flags, identities, boards = score(photos, originals, receipts, fits, geometry, output)
    joint_passes = [state for state in STYLES if all(flags[f"{name}-{state}"] is True for name in DONORS)]
    summary = {
        "sources": sources, "stable_fingerprint": STABLE_SHA, "research_checkpoint": CHECKPOINT,
        "strength": STRENGTH, "native_exports": {name: len(rows["outputs"]) * len(STATES)
                                               for name, rows in receipts.items()},
        "identity": identities, "geometry": geometry, "fit": fits, "scores": scores,
        "passes": flags, "joint_passes": joint_passes, "receipt": digest(receipt_path),
    }
    if boards:
        summary["comparison"] = panel(output / "compare.png", boards)
    (output / "results.json").write_text(json.dumps(summary, indent=2, allow_nan=False) + "\n", encoding="utf-8")
    print(f"Joint passes: {joint_passes}; elapsed {monotonic() - started:.2f}s", flush=True)


if __name__ == "__main__":
    parser = ArgumentParser(description=__doc__)
    parser.add_argument("source", type=Path)
    parser.add_argument("output", type=Path)
    arguments = parser.parse_args()
    run(arguments.source, arguments.output)
