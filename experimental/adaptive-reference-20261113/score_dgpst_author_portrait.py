"""Evaluate completed DGPST renders against the existing ordinary reference fixtures."""
from argparse import ArgumentParser
import json
from pathlib import Path

import numpy as np
from PIL import Image

from probe_ordinary_local_response import (
    MANIFEST_SHA, REPID, REPID_MASKS, STRENGTH, admit, checked_json, checked_record,
    checked_rgb, digest, finish_spatial, inputs, json_to, measure, panel, passed_image, regions, save, scored,
)
from segment import Segmenter


CASES = {
    "gallery/298": "smoke-298-parked",
    "gallery/401": "portrait-401",
    "repid/0804/original": "repid-0804-original",
    "repid/0804/plus25": "repid-0804-plus25-parked-control",
    "repid/1831/original": "repid-1831-original",
    "repid/1831/plus25": "repid-1831-plus25-parked-control",
}
NEGATIVE = ("repid/0804/original", "repid/1831/original")
SAME = "same-298"


def native_source(folder, target_sha, reference_sha):
    receipt = json.loads((folder / "smoke.json").read_bytes())
    if (receipt["target_sha256"], receipt["reference_sha256"]) != (target_sha, reference_sha):
        raise ValueError(f"Unexpected native inputs in {folder}")
    image = checked_rgb(folder / "native.png", receipt["native_sha256"])
    if list(image.shape) != receipt["native_shape"][2:] + [3]:
        raise ValueError(f"Native geometry differs in {folder}")
    return image, receipt


def relative_grade(frame, original, expected, masks, gallery):
    if gallery:
        return scored(frame, original, expected, masks)
    scores = {key: measure(frame, original, expected, area) for key, area in masks.items()}
    available = {key: result for key, result in scores.items() if result["available"]}
    return {"regions": scores, "joint": bool(available) and passed_image(available)}


def run(base, archive, out):
    folder = base / "sage-gallery-source-20261205"
    manifest = checked_json(folder / "manifest.json", MANIFEST_SHA)
    hashes = {row["file"]: row["sha256"] for row in manifest}
    repid = checked_record(base, "repid_report")["pairs"]
    ready = [key for key, name in CASES.items() if (archive / name / "smoke.json").is_file()]
    if not ready:
        raise FileNotFoundError("No native completed cases are present")
    out.mkdir()
    rows, pictures = {}, {}
    segmenter = Segmenter()
    try:
        for key, target, baselines, identity in inputs(base, ready):
            native, receipt = native_source(archive / CASES[key], identity["original"], identity["reference"])
            group, case = key.split("/", 1)
            gallery = group == "gallery"
            h, w = target.shape[:2]
            mapped = np.array(Image.fromarray(native).resize((w, h), Image.Resampling.BILINEAR))
            geometric, aligned = admit(target, mapped)
            product = finish_spatial(target, mapped, STRENGTH)
            colors = {"target": target, **{name: value["on"] for name, value in baselines.items()}, "DGPST": product}
            if gallery:
                actual = checked_rgb(folder / f"{case}_result.jpg", hashes[f"{case}_result.jpg"])
                _, target_aligned = admit(target, actual)
                if not target_aligned:
                    raise ValueError("The gallery comparison has lost alignment")
                expected = finish_spatial(target, actual, STRENGTH)
                masks = {zone: mask for zone, mask in regions(segmenter, target).items()
                         if zone in ("face", "pale", "whole")}
            else:
                person, phase = case.split("/")
                path = base / REPID / person
                expected = target if phase == "original" else checked_rgb(path / "desired.png", repid[person]["files"]["desired"])
                area_path = path / "areas.npz"
                if digest(area_path) != REPID_MASKS[person]:
                    raise ValueError("Archived scoring masks changed")
                with np.load(area_path, allow_pickle=False) as data:
                    masks = dict(data)
            colors["authored"] = expected
            rows[key] = {"native": receipt, "geometry": geometric, "aligned": aligned,
                         "scaled_sha256": save(out / f"{key.replace('/', '-')}.png", product),
                         "scores": {name: relative_grade(value, target, expected, masks, gallery)
                                    for name, value in colors.items() if name not in ("target", "authored")}}
            pictures[key] = colors
        if (archive / SAME / "smoke.json").is_file():
            identity = hashes["298_content.jpg"]
            source = checked_rgb(folder / "298_content.jpg", identity)
            native, check = native_source(archive / SAME, identity, identity)
            restored = np.array(Image.fromarray(native).resize(source.shape[1::-1], Image.Resampling.BILINEAR))
            geometry, aligned = admit(source, restored)
            rows[SAME] = {"native": check, "geometry": geometry, "aligned": aligned,
                          "mean_abs_rgb8": float(np.abs(restored.astype(np.int16) - source).mean()),
                          "exactly_equal": bool(np.array_equal(restored, source))}
    finally:
        segmenter.close()
    positive = [key for key, row in rows.items() if key not in (*NEGATIVE, SAME) and row["aligned"]
                and row["scores"]["DGPST"]["joint"] and not row["scores"]["13"]["joint"]]
    strict = len(rows) == len(CASES) + 1 and len(positive) >= 2 and any(key.startswith("repid/") for key in positive)
    no_negative_failure = all(key in rows and rows[key]["aligned"] and rows[key]["scores"]["DGPST"]["joint"]
                              for key in NEGATIVE) and SAME in rows and rows[SAME]["exactly_equal"]
    report = {"cases": rows, "missing": sorted(set((*CASES, SAME)) - rows.keys()), "new_full": positive,
              "advance": strict and no_negative_failure, "board_sha256": panel(out / "compare.png", pictures)}
    json_to(out / "scores.json", report)
    for key, row in rows.items():
        print(key, row["geometry"], {arm: data["joint"] for arm, data in row.get("scores", {}).items()})


if __name__ == "__main__":
    parser = ArgumentParser(description=__doc__)
    for field in ("base", "archive", "out"):
        parser.add_argument(field, type=Path)
    run(**vars(parser.parse_args()))
