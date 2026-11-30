"""Isolate the display-luma and chroma components of registered lamp changes."""

from argparse import ArgumentParser
import json
from pathlib import Path
from time import monotonic

import cv2
import numpy as np
import torch

from probe_coincident_light_edit import CASES, export, source_targets, target_areas
from probe_gros_local_editor_channel import serving
from probe_lamp_spot_surround import PARENT, PARENT_EXPORTS, PARENT_RESULTS, mae
from probe_target_mirror_chroma import CHECKPOINT, LUMA_INTEGER, STRENGTH, checked_json, checked_rgb, digest, json_to, panel, save
from spatial_workbench import make_spatial_workbench

ARMS = ("luma", "chroma")
ARCHIVED = ("base", "captured", "edited")
BUDGET_SECONDS = 300


def channels(change):
    return (change.astype(np.int32) @ LUMA_INTEGER) / 10000


def share_headroom(original, captured):
    if original.shape != captured.shape:
        raise ValueError("The paired references must have equal dimensions")
    change = captured.astype(np.int16) - original
    light = channels(change)[..., None]
    color = change - light
    base = original.astype(np.int16)
    scale = np.ones_like(light)
    for delta in (light, color, change):
        margin = np.where(delta > 0, 255 - base, base)
        ratios = np.divide(margin, np.abs(delta), out=np.ones_like(margin, dtype=np.float64), where=delta != 0)
        scale = np.minimum(scale, ratios.min(axis=-1, keepdims=True))

    light8 = np.trunc(light * scale).astype(np.int16)
    color8 = np.trunc(color * scale).astype(np.int16)
    variants = {"luma": base + light8, "chroma": base + color8, "combined": base + light8 + color8}
    if any(frame.min() < 0 or frame.max() > 255 for frame in variants.values()):
        raise ValueError("Component decomposition escaped RGB8 bounds")
    if np.max(np.abs(channels(color8))) >= 1:
        raise ValueError("Quantization introduced too much luma in the chroma arm")
    if not np.array_equal(variants["luma"] + variants["chroma"], variants["combined"] + base):
        raise ValueError("Quantized components are no longer additive")

    def retention(actual, intended):
        mass = np.abs(intended).sum()
        return float(np.abs(actual).sum() / mass) if mass else None

    return {name: frame.astype(np.uint8) for name, frame in variants.items()}, dict(
        attenuated_pixels=float((scale < 1).mean()),
        luma_retention=retention(light8, light),
        chroma_retention=retention(color8, color),
        combined_reference_mae=mae(variants["combined"] - captured),
        max_luma_leakage=float(np.max(np.abs(channels(color8)))),
        new_endpoints={name: float(np.any(((frame == 0) | (frame == 255)) & (frame != base), axis=-1).mean())
                       for name, frame in variants.items()},
    )


def prepare(parent, out, previous):
    if set(previous["references"]) != set(CASES):
        raise ValueError("Changed lamp cohort")
    inputs = {}
    for tag, record in previous["references"].items():
        if not record["passed"]:
            raise ValueError(f"Reference did not meet the earlier cutoff at {tag}")
        refs = {name: checked_rgb(parent / tag / f"{name}.png", record["hashes"][name]) for name in ARCHIVED}
        additions, proof = share_headroom(refs["base"], refs["captured"])
        refs.update(additions)
        folder = out / tag
        folder.mkdir(parents=True)
        identities = {key: save(folder / f"{key}.png", rgb) for key, rgb in refs.items()}
        if any(identities[name] != record["hashes"][name] for name in ARCHIVED):
            raise ValueError(f"Frozen reference failed to replay at {tag}")
        inputs[tag] = dict(hashes=identities, **proof)
    return inputs


def relative(change, axis):
    direction = axis.astype(np.float64)
    energy = np.sum(direction ** 2)
    return float(np.sum(change * direction) / energy) if energy else None


def measure(original, states, area):
    target = original[area].astype(np.int16)
    frames = {name: image[area].astype(np.int16) for name, image in states.items()}
    before = frames["base"]
    offsets = {name: frame - before for name, frame in frames.items() if name != "base"}
    pure = {name: offsets[name] for name in ARMS}
    captured, combined = offsets["captured"], offsets["combined"]
    pressure = mae(captured) > 3
    coverage = mae(combined - captured)
    coverage_projection = relative(combined, captured)
    comparable = bool(pressure and coverage <= 1 and .90 <= coverage_projection <= 1.10)
    coefficients = {name: relative(offset, combined) for name, offset in pure.items()}
    to_combined = {name: mae(offset - combined) for name, offset in pure.items()}
    interaction = mae(combined - pure["luma"] - pure["chroma"])
    reproduces = {name: bool(comparable and coefficients[name] >= .75 and abs(coefficients[other]) <= .25
                            and to_combined[name] <= 1 and interaction <= 1)
                  for name, other in (ARMS, ARMS[::-1])}
    original_error = {name: mae(rgb - target) for name, rgb in frames.items()}
    return dict(
        pressure=pressure, comparable=comparable, combined_mae=coverage, combined_projection=coverage_projection,
        projection=coefficients, from_combined=to_combined, interaction_mae=interaction, reproduces=reproduces,
        change={name: mae(offset) for name, offset in offsets.items()},
        original_error=original_error,
        omit_luma_improves=bool(comparable and original_error["combined"] - original_error["chroma"] >= 1),
    )


def score(out, targets, inputs, exports, parent_exports):
    results, summary = {}, {}
    for tag, combinations in exports.items():
        folder = out / tag
        references = {role: checked_rgb(folder / f"{role}.png", identity)
                      for role, identity in inputs[tag]["hashes"].items()}
        results[tag] = {}
        for target, receipt in combinations.items():
            old = parent_exports[tag][target]
            if any(receipt[key] != old[key] for key in (*ARCHIVED, "identical")):
                raise ValueError(f"Existing workbench export drift at {tag}/{target}")
            directory = folder / target
            family, _, scene, _, original = targets[target]
            frames = {role: checked_rgb(directory / f"{role}.png", identity) for role, identity in receipt.items()}
            if not np.array_equal(frames.pop("identical"), original) or any(
                    rgb.shape != original.shape for rgb in frames.values()):
                raise ValueError(f"Identity or size changed at {tag}/{target}")
            rows = {region: measure(original, frames, mask)
                    for region, mask in target_areas(original, scene, family == "gros").items()}
            board = panel(directory / "comparison.png", {
                "target": dict(original=original, base=frames["base"], captured=frames["captured"], edit=frames["edited"]),
                "target split": {role: frames[role] for role in (*ARMS, "combined")},
                "reference": {role: references[role] for role in ARCHIVED},
                "reference split": {role: references[role] for role in (*ARMS, "combined")},
            })
            results[tag][target] = dict(regions=rows, board=board)

        regions = [row for graded in results[tag].values() for row in graded["regions"].values()]
        pressure = sum(row["pressure"] for row in regions)
        count = {arm: sum(row["reproduces"][arm] for row in regions) for arm in ARMS}
        summary[tag] = dict(
            regions=len(regions), pressure=pressure, comparable=sum(row["comparable"] for row in regions),
            reproduces=count, dominant={key: bool(pressure and hits / pressure >= .75) for key, hits in count.items()},
            omit_luma_improves=sum(row["omit_luma_improves"] for row in regions),
        )
    return results, summary


def check_routes(folder, directions):
    routes = {"identity": 0, "spatial": 0}
    for path in folder.glob("*.json"):
        diagnostics = json.loads(path.read_bytes())["diagnostics"]
        if diagnostics["engine"] != "spatial" or diagnostics["certified_aligned"]["accepted"]:
            raise ValueError("The comparison requires the native spatial analysis path")
        mode = "identity" if diagnostics["exact_identity"] else "spatial"
        routes[mode] += 1
    if routes != {"identity": directions, "spatial": 6 * directions}:
        raise ValueError(f"Unexpected analysis routes: {routes}")
    return routes


def smoke_test():
    base = np.array([[[30, 60, 80], [0, 240, 254], [250, 15, 8]]], dtype=np.uint8)
    unchanged, _ = share_headroom(base, base)
    if not all(np.array_equal(frame, base) for frame in unchanged.values()):
        raise ValueError("No-op decomposition altered the input")
    pair, _ = share_headroom(base[:, :1], base[:, :1] + 17)
    if not (np.array_equal(pair["luma"], base[:, :1] + 17) and np.array_equal(pair["chroma"], base[:, :1])):
        raise ValueError("Pure luma control crossed components")
    edge = np.array([[[100, 200, 240], [90, 202, 250], [216, 49, 7]]], dtype=np.uint8)
    _, stats = share_headroom(base, edge)
    if stats["attenuated_pixels"] == 0:
        raise ValueError("Headroom-limited control did not exercise the gamut guard")


def run(base, out):
    began = monotonic()
    torch.set_num_threads(4)
    cv2.setNumThreads(1)
    smoke_test()
    parent = base / PARENT
    frozen = checked_json(parent / "results.json", PARENT_RESULTS)
    original_exports = checked_json(parent / "exports.json", PARENT_EXPORTS)
    if STRENGTH != .8 or frozen["checkpoint"] != CHECKPOINT:
        raise ValueError("Frozen baseline strength or model changed")
    out.mkdir()
    inputs = prepare(parent, out, frozen)
    json_to(out / "inputs.json", inputs)
    targets = source_targets(base)
    with serving(make_spatial_workbench(out / "session", enhanced=True)) as server:
        if server.store.engine.checkpoint_sha != CHECKPOINT:
            raise ValueError("Unexpected workbench checkpoint")
        exports = export(server, out, inputs, targets)
    json_to(out / "exports.json", exports)
    routes = check_routes(out / "session" / "mappings", len(inputs) * len(targets))
    cases, summary = score(out, targets, inputs, exports, original_exports)
    dominance = {arm: sum(row["dominant"][arm] for row in summary.values()) for arm in ARMS}
    comparable = sum(row["comparable"] for row in summary.values())
    improvements = sum(row["omit_luma_improves"] for row in summary.values())
    if sum(row["regions"] for row in summary.values()) != 88 or sum(row["pressure"] for row in summary.values()) != 83:
        raise ValueError("Frozen scoring scope changed")
    result = dict(
        protocol=digest(Path(__file__).with_name("lamp-luma-chroma-factorial-protocol.md")),
        script=digest(Path(__file__)), parent=PARENT_RESULTS, parent_exports=PARENT_EXPORTS,
        input_sha256=digest(out / "inputs.json"), receipt_sha256=digest(out / "exports.json"),
        checkpoint=CHECKPOINT, strength=STRENGTH, routes=routes, cases=cases, summary=summary, dominance=dominance,
        prioritize_shadow=bool(dominance["luma"] >= 3 and dominance["chroma"] == 0
                               and comparable and improvements / comparable >= .5),
    )
    if monotonic() - began > BUDGET_SECONDS:
        raise TimeoutError("The stage exceeded 300 seconds")
    json_to(out / "results.json", result)
    print(summary, "prioritize_shadow =", result["prioritize_shadow"], flush=True)
    print(f"Elapsed {monotonic() - began:.2f} seconds", flush=True)


if __name__ == "__main__":
    parser = ArgumentParser(description=__doc__)
    parser.add_argument("base", type=Path)
    parser.add_argument("out", type=Path)
    run(**vars(parser.parse_args()))
