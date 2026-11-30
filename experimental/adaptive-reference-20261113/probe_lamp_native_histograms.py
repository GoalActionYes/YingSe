"""Factorial audit at the frozen 13 reference histogram input.

The ordinary-RGB split could not reproduce the actual Beyond RGB lamp change
once gamut was enforced. This post-run supplement uses all four existing
lamp pairs and the five same targets. Mix measured native Y' and Cb/Cr
marginals between each base/captured pair without changing the target path.
Reproduce both endpoints pixel for pixel before scoring the two new arms.
Use the primary pressure/reproduction thresholds, including all 83 pressure
regions. When comparing absolute target error, use the actual captured output.
Limit CPU/GPU wall time to 120 seconds per execution. The mixed histograms are
an internal intervention; the result cannot separate real light from editing.
"""

from argparse import ArgumentParser
import json
from pathlib import Path
from time import monotonic

import numpy as np
import torch

from probe_coincident_light_edit import source_targets, target_areas
from probe_lamp_luma_chroma_factorial import ARMS, measure
from probe_target_mirror_chroma import CHECKPOINT, STRENGTH, checked_json, checked_rgb, digest, json_to, save
from spatial_render import PreparedSpatial, SpatialEngine, finish_spatial

BUDGET_SECONDS = 120


def histogram(engine, rgb):
    return engine.api["batch_histogram_1D"](engine.api["srgb_to_ycbcr"](engine.analysis(rgb)))


def describe(tensors):
    base = tensors["base"]
    return {name: (.5 * (tensor - base).abs().sum(dim=-1))[0].tolist()
            for name, tensor in tensors.items()}


@torch.inference_mode()
def render(engine, target, style_histograms):
    content = engine.analysis(target)
    content_histogram = engine.api["batch_histogram_1D"](engine.api["srgb_to_ycbcr"](content))
    features = engine.api["TF"].resize(content, (64, 64), antialias=True)
    output = {}
    for name, style in style_histograms.items():
        grid = engine.api["lowpass"](engine.model.apply_grid(features, torch.cat([content_histogram, style], dim=1)))
        prepared = PreparedSpatial(engine, grid, {})
        output[name] = finish_spatial(target, prepared.apply(target), STRENGTH)
    return output


def run(base, primary, out):
    began = monotonic()
    torch.set_num_threads(2)
    report = json.loads((primary / "results.json").read_bytes())
    inputs = checked_json(primary / "inputs.json", report["input_sha256"])
    original = checked_json(primary / "exports.json", report["receipt_sha256"])
    targets = source_targets(base)
    engine = SpatialEngine(profile="multiref-v1")
    if engine.checkpoint_sha != CHECKPOINT or report["checkpoint"] != CHECKPOINT or STRENGTH != .8:
        raise ValueError("Unexpected model identity")
    out.mkdir()
    saved, histogram_changes = {}, {}
    for tag, item in inputs.items():
        photos = {role: checked_rgb(primary / tag / f"{role}.png", value) for role, value in item["hashes"].items()}
        measured = {role: histogram(engine, image) for role, image in photos.items()}
        neutral, lit = measured["base"], measured["captured"]
        arms = dict(base=neutral, captured=lit,
                    luma=torch.cat((lit[:, :1], neutral[:, 1:]), dim=1),
                    chroma=torch.cat((neutral[:, :1], lit[:, 1:]), dim=1))
        histogram_changes[tag] = dict(
            direct=describe(arms),
            ordinary_rgb=describe(measured),
            ordinary_rgb_combined_to_captured=(.5 * (measured["combined"] - lit).abs().sum(dim=-1))[0].tolist(),
            ordinary_rgb_interaction=(.5 * (measured["combined"] - measured["luma"] - measured["chroma"]
                                           + neutral).abs().sum(dim=-1))[0].tolist(),
        )
        saved[tag] = {}
        for target, (_, _, _, _, image) in targets.items():
            path = out / tag / target
            path.mkdir(parents=True)
            grade = render(engine, image, arms)
            for name in ("base", "captured"):
                old = checked_rgb(primary / tag / target / f"{name}.png", original[tag][target][name])
                if not np.array_equal(old, grade[name]):
                    raise ValueError(f"Direct histogram endpoints differ from original workbench at {tag}/{target}/{name}")
            saved[tag][target] = {name: save(path / f"{name}.png", pixels) for name, pixels in grade.items()}
    json_to(out/"exports.json", saved)
    cases, summary = {}, {}
    for tag, entries in saved.items():
        cases[tag] = {}
        for target, identities in entries.items():
            family, _, scene, _, target_image = targets[target]
            path = out / tag / target
            photos = {role: checked_rgb(path / f"{role}.png", identity) for role, identity in identities.items()}
            photos["combined"] = photos["captured"]
            cases[tag][target] = {region: measure(target_image, photos, area)
                                  for region, area in target_areas(target_image, scene, family == "gros").items()}
        regions = [row for scores in cases[tag].values() for row in scores.values()]
        summary[tag] = dict(
            pressure=sum(row["pressure"] for row in regions),
            reproduces={arm: sum(row["reproduces"][arm] for row in regions) for arm in ARMS},
            omit_luma_improves=sum(row["omit_luma_improves"] for row in regions),
            original_error_areas_over_3={arm: sum(row["original_error"][arm] > 3 for row in regions)
                                         for arm in ("base", "captured", *ARMS)},
        )
    if sum(row["pressure"] for row in summary.values()) != 83 or monotonic() - began > BUDGET_SECONDS:
        raise ValueError("Changed frozen regions or exceeded budget")
    json_to(out/"results.json", dict(
        source_sha256=digest(Path(__file__)), checkpoint=CHECKPOINT,
        primary_sha256=digest(primary/"results.json"), receipt_sha256=digest(out/"exports.json"),
        native_histogram_changes=histogram_changes, summary=summary, cases=cases))
    print(summary, flush=True)
    print(f"Histogram audit elapsed {monotonic()-began:.2f} seconds", flush=True)


if __name__ == "__main__":
    parser = ArgumentParser(description=__doc__)
    for label in ("base", "primary", "out"):
        parser.add_argument(label, type=Path)
    run(**vars(parser.parse_args()))
