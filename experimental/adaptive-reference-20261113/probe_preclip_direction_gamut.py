"""Test direction-preserving gamut bounds in the internal 13-series color space."""
from argparse import ArgumentParser
from hashlib import sha256
import json
from pathlib import Path

import numpy as np
import torch

from probe_fuji_classic_chrome import areas as portrait_areas
from probe_global_warm_light_look_overlap import cohorts
from probe_lutbench_shared_look_coverage import measure
from probe_openstill_look_intake import apply_table, read_tables
from probe_preclip_warm_grid_replay import PostGuide, cache_index, preclip
from probe_reference_black_bars import FILES, load
from probe_target_mirror_chroma import STRENGTH, checked_rgb, digest, json_to, panel, save
from spatial_render import SpatialEngine, finish_spatial


PROTOCOL = Path(__file__).with_name("preclip-direction-gamut-protocol.md")
ARCHIVES = {"fuji": ("fuji-classic-chrome-v1", "portrait", ""),
            "screen": ("uw-screen-light-control-v1", "zoom_video2", "base-")}
STATES = ("off", "on")


def constrain(anchor, raw):
    delta = raw - anchor
    limit = np.full_like(delta, np.inf)
    np.divide(np.where(delta > 0, 1 - anchor, -1 - anchor), delta, out=limit, where=delta != 0)
    fraction = np.minimum(1., limit.min(axis=-1, keepdims=True))
    return np.where(fraction == 1., raw, anchor + fraction * delta), fraction[..., 0]


def controls():
    anchor = np.array([[[.90, .1, -.2], [.25, .31, -.1]]], dtype=np.float32)
    requested = np.array([[[1.3, .7, -.4], [.20, .12, .2]]], dtype=np.float32)
    results, fraction = constrain(anchor, requested)
    np.testing.assert_allclose(fraction, [[.25, 1]], atol=1e-6)
    np.testing.assert_allclose(results[0, 0], [1, .25, -.25], atol=1e-6)
    np.testing.assert_array_equal(results[0, 1], requested[0, 1])
    exact, _ = constrain(anchor, anchor)
    np.testing.assert_array_equal(exact, anchor)


def render(base, out, engine, post, family):
    archive, route, prefix = ARCHIVES[family]
    root = base / archive / "13"
    index = cache_index(root)
    input_hash = FILES[f"{family}-target"][1]
    target = load(base, f"{family}-target")
    anchor = post.inverse(target.astype(np.float32) / 255)
    grid_records = {}
    for state in STATES:
        ref_hash = FILES[f"{family}-{state}"][1]
        record = index[input_hash, ref_hash]
        diagnostics = record["diagnostics"]
        if diagnostics["certified_aligned"]["accepted"] or diagnostics["exact_identity"]:
            raise ValueError("Expected native spatial-grid case")
        with np.load(root / "cache" / (record["cache_key"] + ".npz"), allow_pickle=False) as data:
            grid = data["grid"]
        grid_hash = sha256(grid.tobytes()).hexdigest()
        if grid_hash != diagnostics["grid_sha256"] or grid.shape != (1, 13, 8, 16, 16):
            raise ValueError("Archived spatial grid differs")
        grid_records[state] = grid, grid_hash
    raw = preclip(engine, target, [grid_records[state][0] for state in STATES])
    archive_receipt = json.loads((base / archive / "exports.json").read_bytes())["13"]["outputs"][route]
    report, decoded = {}, {}
    for state, values in zip(STATES, raw, strict=True):
        name = f"{prefix}{state}"
        original = checked_rgb(root / "cases" / route / f"{name}.png",
                               archive_receipt[name]["output"])
        single = np.rint(post(values).clip(0, 1) * 255).astype(np.uint8)
        replay = finish_spatial(target, single, STRENGTH)
        delta = np.abs(np.subtract(replay, original, dtype=np.int16))
        if delta.max() > 1 or delta.mean() > .001:
            raise AssertionError("The reference workbench replay changed")
        candidate, fraction = constrain(anchor, values)
        cleaned = np.rint(post(candidate).clip(0, 1) * 255).astype(np.uint8)
        output = finish_spatial(target, cleaned, STRENGTH)
        saved = save(out / f"{family}-{state}.png", output)
        decoded[state] = {"13": original, "half": finish_spatial(target, original, .5), "gamut": output}
        report[state] = {"output_sha256": saved, "grid_sha256": grid_records[state][1],
                         "projection_pixel_fraction": float(np.mean(fraction < 1)),
                         "changed_output_fraction": float(np.mean(np.any(output != original, axis=-1))),
                         "normal_replay_mae": float(delta.mean()), "normal_replay_max": int(delta.max())}
    return target, decoded, report


def evaluate(base, out, family, target, decoded):
    if family == "fuji":
        masks = portrait_areas(target, "portrait")
        after = load(base, "fuji-truth")
    else:
        _, _, _, masks, _ = cohorts(base)["gros"]
        table = read_tables(base / "openstill-look-intake-source")[0]["golden-hour"]
        after = apply_table(target, table)
    expected = finish_spatial(target, after, STRENGTH)
    rows = {}
    for arm in ("13", "half", "gamut"):
        off, on = [decoded[state][arm] for state in STATES]
        rows[arm] = {
            name: {"off": measure(off, target, target, mask), "on": measure(on, target, expected, mask),
                   "increment": measure(on, target, expected, mask, before=off)}
            for name, mask in masks.items()
        }
    rows["comparison"] = panel(out / f"{family}-comparison.png", {
        "no edit": {"target": target, **decoded["off"]},
        "edited": {"expected": expected, **decoded["on"]},
    })
    return rows


def run(base, out, reverse):
    torch.set_num_threads(2)
    out.mkdir()
    controls()
    engine = SpatialEngine(profile="multiref-v1")
    post = PostGuide(engine)
    directions = tuple(reversed(ARCHIVES)) if reverse else tuple(ARCHIVES)
    frames = {name: render(base, out, engine, post, name) for name in directions}
    rendered = {name: row[2] for name, row in frames.items()}
    json_to(out / "rendered.json", rendered)
    result = {name: evaluate(base, out, name, *frames[name][:2]) for name in ARCHIVES}
    json_to(out / "results.json", {"protocol_sha256": digest(PROTOCOL), "checkpoint": engine.checkpoint_sha,
                                   "strength": STRENGTH, "rendered": rendered, "scores": result})


if __name__ == "__main__":
    parser = ArgumentParser(description=__doc__)
    parser.add_argument("base", type=Path)
    parser.add_argument("out", type=Path)
    parser.add_argument("--reverse", action="store_true")
    run(**vars(parser.parse_args()))
