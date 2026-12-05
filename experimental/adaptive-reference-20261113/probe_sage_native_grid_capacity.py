"""Measure held-out color replay with the frozen native spatial renderer."""

from argparse import ArgumentParser
from pathlib import Path
from time import monotonic

import numpy as np
import scipy
import torch

from probe_commons_authored_portrait_replay import admit, regions
from probe_gros_local_grid_capacity import block_split, render_case
from probe_sage_gallery_colour_replay import CASES, checked_sources, scored
from probe_target_mirror_chroma import CHECKPOINT, STRENGTH, checked_json, checked_rgb, digest, json_to, panel, save
from reference_color_app.media import decode_image
from segment import Segmenter
from spatial_render import SpatialEngine, finish_spatial


BASELINE_SHA = "4f5838257df8013159a0bc008b58057fb6feaf172753e783547f38ec673a110e"
PROTOCOL = Path(__file__).with_name("sage-native-grid-capacity-protocol.md")
BUDGET_SECONDS = 480


def compare_case(source, prior, out, case, record, engine, segmenter):
    original = decode_image(source / f"{case}_content.jpg")
    published = decode_image(source / f"{case}_result.jpg")
    geometry, aligned = admit(original, published)
    if aligned != record["aligned"]:
        raise ValueError(f"Upstream alignment admission changed: {case}")
    if not aligned:
        return dict(aligned=False, geometry=geometry)
    baseline = checked_rgb(prior / case / "13-export.png", record["baseline"]["13"]["export"])
    if baseline.shape != original.shape:
        raise ValueError(f"Upstream output dimensions changed: {case}")

    areas = {key: val for key, val in regions(segmenter, original).items() if key in ("whole", "face", "pale")}
    full = {}
    frames, expected, folds, controls = render_case(engine, original, published, areas, case == "834", full_frames=full)
    np.testing.assert_array_equal(expected, finish_spatial(original, published, STRENGTH))
    split = block_split(*original.shape[:2], 16).reshape(original.shape[:2])
    holdout = {arm: scored(frame, original, expected, areas) for arm, frame in frames.items()}
    for fold, left_out in enumerate((~split, split)):
        for arm in frames:
            np.testing.assert_array_equal(frames[arm][left_out], full[f"{arm}-fold{fold}"][left_out])
    measured = {}
    for arm in frames:
        measured[arm] = [
            scored(full[f"{arm}-fold{fold}"], original, expected,
                   {name: mask & left_out for name, mask in areas.items()})
            for fold, left_out in enumerate((~split, split))
        ]
    scene_out = out / case
    scene_out.mkdir()
    hashes = {name: save(scene_out / f"{name}.png", rgb)
              for name, rgb in {"expected": expected, **frames, **full}.items()}
    board = panel(scene_out / "compare.png", {
        case: {"content": original, "ordinary 13": baseline, "color only": full["shared-fold0"],
               "spatial grid": full["spatial-fold0"], "published 80 pct": expected}})
    return dict(aligned=True, geometry=geometry, folds=folds, controls=controls,
                holdout=holdout, by_fold=measured, hashes=hashes, board_sha256=board,
                ordinary_13=scored(baseline, original, expected, areas))


def run(source, prior, out, reverse):
    start = monotonic()
    archived = checked_json(prior / "results.json", BASELINE_SHA)
    if checked_sources(source) != archived["sources"]:
        raise ValueError("Gallery source identities changed")
    torch.set_num_threads(4)
    engine = SpatialEngine("multiref-v1")
    if archived["strength"] != STRENGTH or engine.checkpoint_sha != CHECKPOINT or scipy.__version__ != "1.18.1":
        raise ValueError("Frozen renderer, strength or SciPy changed")
    out.mkdir()
    rows = {}
    segmenter = Segmenter()
    try:
        for case in sorted(CASES, reverse=reverse):
            if monotonic() - start > BUDGET_SECONDS:
                raise TimeoutError("The recorded per-order budget has expired")
            row = compare_case(source, prior, out, case, archived["cases"][case], engine, segmenter)
            rows[case] = row
            print(case, row["aligned"], {arm: val["joint"] for arm, val in row.get("holdout", {}).items()},
                  flush=True)
    finally:
        segmenter.close()
    counts = {arm: sum(row.get("holdout", {}).get(arm, {}).get("joint", False) for row in rows.values())
              for arm in ("shared", "spatial")}
    counts["aligned"] = sum(case["aligned"] for case in rows.values())
    json_to(out / "results.json", dict(cases=dict(sorted(rows.items())), counts=counts,
            parent=BASELINE_SHA, checkpoint=CHECKPOINT, strength=STRENGTH, scipy=scipy.__version__,
            probe_sha256=digest(Path(__file__)), protocol_sha256=digest(PROTOCOL)))
    seconds = monotonic() - start
    print(counts, "seconds", seconds, flush=True)
    if seconds > BUDGET_SECONDS:
        raise TimeoutError("The recorded per-order budget has expired")


if __name__ == "__main__":
    parser = ArgumentParser(description=__doc__)
    parser.add_argument("source", type=Path)
    parser.add_argument("prior", type=Path)
    parser.add_argument("out", type=Path)
    parser.add_argument("--reverse", action="store_true")
    args = parser.parse_args()
    run(args.source, args.prior, args.out, args.reverse)
