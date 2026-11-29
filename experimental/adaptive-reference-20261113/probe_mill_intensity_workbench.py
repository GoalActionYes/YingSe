"""Develop a physical-light intensity comparator for the ordinary workbench."""
from argparse import ArgumentParser
from pathlib import Path

import numpy as np
import torch

from probe_coincident_light_edit import source_targets
from probe_gros_local_editor_channel import serving
from probe_gros_mixed_light_transfer import difference
from probe_laval_film_b_workbench import TARGETS
from probe_matched_wall_warmth_workbench import target_areas
from probe_shared_authored_tone_admission import support
from probe_target_mirror_chroma import CHECKPOINT, STRENGTH, checked_json, checked_rgb, digest, json_to, panel
from probe_warmth_development_workbench import (
    STABLE_SHA, Case, Picture, export_cases, read_export, record_routes, research13, stable,
)


LIGHTS = {
    "9": "a16f66d46eea61822ee2cbb35588a9617ef3828418865084e5972d87983d2276",
    "10": "7842dacc5a28bcf3e6a1b205335dca6037d1caf07f8ff1121a6d211a461e6294",
    "11": "8f0025de98fafc40db27c0b295a49e72aff4a50918fe93ffa4cde07647de41f2",
}
REGIONS = {"cloth": (320, 5, 349, 17), "bottle": (85, 77, 105, 96), "cup": (235, 173, 256, 195)}
PAIRS = (("9", "10"), ("10", "11"))
PREFLIGHT = "1955df829da1cfd0617113192278d945b8c420eb96cedbc66e849c7ca33c262f"


def source_scores(images):
    result = {}
    for first, second in PAIRS:
        pair = result[f"{first}-{second}"] = {}
        for name, (left, top, right, bottom) in REGIONS.items():
            a, b = (images[level][top:bottom, left:right] for level in (first, second))
            common = support(a) & support(b)
            if not common.any():
                raise ValueError(f"No supported source pixels in {name}")
            pair[name] = dict(common_coverage=float(common.mean()), **difference(a, b, common))
    return result


def score_targets(targets, out, receipts, references):
    report = {}
    for name, (family, _, scene, path, original) in targets.items():
        row = report[name] = {}
        areas = target_areas(original, scene, family == "gros")
        areas["whole"] = np.ones(original.shape[:2], dtype=bool)
        board = {"target": {"original": original}, "reference": references}
        for kind, receipt in receipts.items():
            root = out / kind
            target_hash = receipt["targets"][name]
            if digest(path) != target_hash:
                raise ValueError(f"Changed target for {name}")
            identity = read_export(root / f"identity-{target_hash}.png",
                                   receipt["identities"][target_hash], original.shape)
            if not np.array_equal(identity, original):
                raise ValueError("Same-image output is not exact")
            photos = {level: read_export(root / "cases" / name / f"{level}.png",
                                         receipt["outputs"][name][level]["output"], original.shape)
                      for level in LIGHTS}
            board[kind] = photos
            row[kind] = {
                f"{first}-{second}": {zone: difference(photos[first], photos[second], mask)
                                     for zone, mask in areas.items()}
                for first, second in PAIRS
            }
        row["board"] = panel(out / f"{name}.png", board)
    return report


def run(base, out):
    torch.set_num_threads(4)
    folder = base / "mill-fixed-intensity-v1"
    initial = checked_json(folder / "run-a" / "results.json", PREFLIGHT)
    if not initial["alignment"]["passed"] or STRENGTH != .8:
        raise ValueError("Unexpected source geometry or workbench strength")
    variants = {level: Picture(folder / f"Test14-level-{level}.png", identifier)
                for level, identifier in LIGHTS.items()}
    sources = {level: checked_rgb(picture.path, picture.sha256) for level, picture in variants.items()}
    if any(arr.shape != (400, 600, 3) for arr in sources.values()):
        raise ValueError("Unexpected source shape")
    records = source_targets(base)
    selected = {name: records[name] for name in TARGETS}
    cases = {name: Case(Picture(row[3], digest(row[3])), variants, {})
             for name, row in selected.items()}
    out.mkdir()
    receipts = {}
    for kind, factory in (("stable", stable), ("13", research13)):
        engine = out / kind
        engine.mkdir()
        with serving(factory(engine / "session")) as server:
            receipt = export_cases(server, engine, cases)
            record_routes(engine / "session", receipt)
            receipts[kind] = receipt
    json_to(out / "exports.json", receipts)
    targets = score_targets(selected, out, receipts, sources)
    json_to(out / "results.json", dict(script=digest(Path(__file__)),
            protocol=digest(Path(__file__).with_name("mill-intensity-workbench-protocol.md")),
            preflight=PREFLIGHT, reference_png=LIGHTS, region_bounds=REGIONS,
            stable=STABLE_SHA, checkpoint=CHECKPOINT, strength=STRENGTH,
            source=source_scores(sources), targets=targets, receipt=digest(out / "exports.json")))
    print("Exported", len(variants) * len(selected) * len(receipts),
          "cross-image PNGs and verified the four workbench same-image controls.", flush=True)


if __name__ == "__main__":
    parser = ArgumentParser(description=__doc__)
    parser.add_argument("base", type=Path)
    parser.add_argument("out", type=Path)
    run(**vars(parser.parse_args()))