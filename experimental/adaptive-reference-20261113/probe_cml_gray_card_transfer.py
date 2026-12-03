"""Compare published same-frame gray-card corrections via both workbench export paths."""

from argparse import ArgumentParser
from pathlib import Path

import numpy as np
import torch

from probe_gros_local_editor_channel import serving
from probe_target_mirror_chroma import CHECKPOINT, STRENGTH, checked_rgb, digest, json_to, panel, save
from probe_warmth_development_workbench import (
    STABLE_SHA, Case, Picture, export_cases, read_export, record_routes, research13, stable,
)
from spatial_render import finish_spatial
from warm_capture_preflight import registration


INPUT_HASHES = {
    "5600": {
        "leveled": "3d513f65d7fa76197a233d5144e00ca302556f9365da658862a7cadf29120e45",
        "balanced": "7bf3a89bbed2573b93baa87e99b5834a6292c57cd7a2183af7bf4405c4e50820",
    },
    "4400": {
        "leveled": "d6ef5a5323ff6c4afb98ea867095130bace089dd8b38f0cc1af58876e5d57a28",
        "balanced": "d51655a8d96bc43fbc67e61ef04da30543cb02c36bd6f8e16ff38b713c41a24e",
    },
}
NEUTRALS = {"mid_gray": (1181, 610, 1270, 739), "white_strip": (1040, 559, 1130, 575)}
CHEEKS = {
    "5600": {
        "left_person_left_cheek": (694, 216, 716, 239), "left_person_right_cheek": (784, 217, 805, 240),
        "right_person_left_cheek": (1232, 269, 1258, 295), "right_person_right_cheek": (1339, 267, 1358, 287),
    },
    "4400": {
        "left_person_left_cheek": (721, 233, 746, 254), "left_person_right_cheek": (800, 232, 821, 253),
        "right_person_left_cheek": (1256, 259, 1278, 280), "right_person_right_cheek": (1353, 257, 1371, 279),
    },
}
MAX_ERROR = 3.0
MIN_RESPONSE = 0.75


def regions(light):
    return dict(whole=(0, 0, 1560, 878), **NEUTRALS, **CHEEKS[light])


def crop(image, box):
    left, top, right, bottom = box
    return image[top:bottom, left:right].astype(np.float64)


def measure(source, authored, leveled, balanced, boxes):
    results = {}
    for region, box in boxes.items():
        base, want, off, on = (crop(image, box) for image in (source, authored, leveled, balanced))
        effect = want - base
        expected_mae = float(np.abs(effect).mean())
        off_error = float(np.abs(off - base).mean())
        on_error = float(np.abs(on - want).mean())
        response = None
        if region in NEUTRALS and expected_mae >= MAX_ERROR:
            response = float(np.sum((on - off) * effect) / np.sum(effect * effect))
        results[region] = dict(expected_mae=expected_mae, leveled_error=off_error, balanced_error=on_error,
                               response=response, passed=off_error <= MAX_ERROR and on_error <= MAX_ERROR
                               and (response is None or response >= MIN_RESPONSE))
    return results


def run(source, out):
    torch.set_num_threads(4)
    out.mkdir()
    images = {}
    pictures = {}
    author = {}
    for light, hashes in INPUT_HASHES.items():
        images[light] = {}
        pictures[light] = {}
        for role, expected in hashes.items():
            suffix = "" if role == "leveled" else "-balanced"
            pixels = checked_rgb(source / f"{light}{suffix}.jpg", expected)
            if pixels.shape != (878, 1560, 3):
                raise ValueError("Unexpected published image geometry")
            images[light][role] = pixels
            path = out / f"{light}-{role}-input.png"
            pictures[light][role] = Picture(path, save(path, pixels))
        base, edited = images[light].values()
        registered = registration(base, edited)
        expected_pixels = finish_spatial(base, edited, STRENGTH)
        expected_file = out / f"{light}-expected.png"
        bounds = regions(light)
        author[light] = dict(registration=registered, expected=save(expected_file, expected_pixels),
                             areas={name: dict(rectangle=box, mae=float(np.abs(
                                 crop(expected_pixels, box) - crop(base, box)).mean()))
                                    for name, box in bounds.items()})
        images[light]["expected"] = expected_pixels

    if not all(row["registration"]["passed"] for row in author.values()):
        raise ValueError("Could not register same-frame author pairs")
    if not any(case["areas"][region]["mae"] >= MAX_ERROR for case in author.values() for region in NEUTRALS):
        raise ValueError("Neither author pair has sufficient neutral change")

    cases = {a: Case(pictures[a]["leveled"], pictures[b], {}) for a, b in (("5600", "4400"), ("4400", "5600"))}
    result = {}
    receipts = {}
    for label, factory in (("stable", stable), ("13", research13)):
        folder = out / label
        folder.mkdir()
        with serving(factory(folder / "session")) as server:
            receipt = export_cases(server, folder, cases)
            record_routes(folder / "session", receipt)
        receipts[label] = receipt

    for light in cases:
        control = images[light]
        original, expected = control["leveled"], control["expected"]
        boards = {"target": {"original": original, "author": expected}}
        result[light] = {}
        for label, receipt in receipts.items():
            folder = out / label
            sha = receipt["targets"][light]
            identity = read_export(folder / f"identity-{sha}.png", receipt["identities"][sha], original.shape)
            outputs = {role: read_export(folder / "cases" / light / f"{role}.png", row["output"], original.shape)
                       for role, row in receipt["outputs"][light].items()}
            scores = measure(original, expected, outputs["leveled"], outputs["balanced"], regions(light))
            identical = bool(np.array_equal(identity, original))
            result[light][label] = dict(identity=identical,
                                         passed=identical and all(r["passed"] for r in scores.values()),
                                         regions=scores)
            boards[label] = outputs
        panel(out / f"{light}-compare.png", boards)

    json_to(out / "workbench-results.json", dict(
        sources=INPUT_HASHES, strength=STRENGTH, stable=STABLE_SHA, research=CHECKPOINT,
        author=author, workbenches=result, receipts=receipts,
    ))
    print({light: {label: row["passed"] for label, row in case.items()} for light, case in result.items()})


if __name__ == "__main__":
    parser = ArgumentParser(description=__doc__)
    parser.add_argument("source", type=Path)
    parser.add_argument("out", type=Path)
    args = parser.parse_args()
    run(args.source, args.out)
