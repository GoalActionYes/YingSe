"""Check which color components existing two-image exports are missing."""

from argparse import ArgumentParser
from pathlib import Path
from time import monotonic

import numpy as np

from probe_authored_output_envelope import ARCHIVES, PHASES, archive_outputs, optional_dlut, read_archive, score
from probe_authored_portrait_axis_limits import cohort
from probe_canon_authored_cross_scene import reference_pairs
from probe_lutbench_shared_look_coverage import LUMA
from probe_target_mirror_chroma import json_to, panel, save
from probe_warmth_development_workbench import STRENGTH
from spatial_render import finish_spatial


METHODS = ("split", "ideal-chroma", "ideal-luma")


def reconstruct(light, color):
    light = light[..., None]
    room = np.where(color >= 0, 255 - light, light)
    maximum = np.divide(room, np.abs(color), out=np.full_like(color, np.inf), where=color != 0)
    scale = np.minimum(1., maximum.min(axis=-1, keepdims=True))
    rgb = np.rint((light + color * scale).clip(0, 255)).astype(np.uint8)
    return rgb, float((scale < 1).mean())


def distance(value, lower, upper, room):
    return np.maximum(np.maximum(lower - value, value - upper) - room, 0)


def bounds(available, goal, available_y, goal_y):
    bright = distance(goal_y, available_y.min(axis=0), available_y.max(axis=0), .5) / (3 * max(LUMA))
    dark = np.zeros_like(goal_y)
    for one, other in ((0, 1), (0, 2), (1, 2)):
        known = available[..., one].astype(np.int16) - available[..., other]
        expected = goal[..., one].astype(np.int16) - goal[..., other]
        minima = np.minimum(known.min(axis=0), 0)
        maxima = np.maximum(known.max(axis=0), 0)
        dark = np.maximum(dark, distance(expected, minima, maxima, 1) / 3)
    return {"luma": bright, "chroma": dark}


def signed_component(result, target, expected, area, before):
    observed = (result.astype(np.int16) - before)[area].astype(float)
    intended = (expected.astype(np.int16) - target)[area].astype(float)
    seen_y, wanted_y = observed @ LUMA, intended @ LUMA
    measurements = {"luma": (seen_y, wanted_y),
                    "chroma": (observed - seen_y[:, None], intended - wanted_y[:, None])}
    values = {}
    for label, (used, wanted) in measurements.items():
        magnitude = float(np.abs(wanted).mean())
        values[label] = {"expected_mae": magnitude, "error": float(np.abs(used - wanted).mean()),
                         "projection": float((used * wanted).sum() / (wanted * wanted).sum())
                         if magnitude >= 1 else None}
    return values


def decompose(images, goal):
    available = np.stack(images)
    available_y = available @ LUMA
    goal_y = goal @ LUMA
    light = np.clip(goal_y, available_y.min(axis=0), available_y.max(axis=0))
    desired = goal - goal_y[..., None]
    all_colors = available - available_y[..., None]
    smallest = np.argmin(np.abs(all_colors - desired).sum(axis=-1), axis=0)
    chroma = np.take_along_axis(all_colors, smallest[None, ..., None], axis=0)[0]
    frames = {mode: reconstruct(light if mode != "ideal-luma" else goal_y,
                                chroma if mode != "ideal-chroma" else desired) for mode in METHODS}
    errors = bounds(available, goal, available_y, goal_y)
    return frames, errors, np.bincount(smallest.ravel(), minlength=len(images)).tolist()


def analyze(out, name, raw, expected, pool, masks):
    keys = sorted(pool)
    images, assets, floors, picks, clipped = {}, {}, {}, {}, {}
    for phase, goal in zip(PHASES, (raw, expected), strict=True):
        versions, errors, winners = decompose([pool[key][phase] for key in keys], goal)
        images[phase] = {key: row[0] for key, row in versions.items()}
        clipped[phase] = {key: row[1] for key, row in versions.items()}
        picks[phase] = dict(zip(keys, winners, strict=True))
        floors[phase] = {axis: {part: float(field[mask].mean()) for part, mask in masks.items() if mask.sum() >= 64}
                         for axis, field in errors.items()}
        assets[phase] = {arm: save(out / f"{name}-{phase}-{arm}.png", frame)
                         for arm, frame in images[phase].items()}
    output = {}
    for method in METHODS:
        selected = tuple(images[phase][method] for phase in PHASES)
        output[method] = score(selected, raw, expected, masks)
        output[method]["actual_components"] = {
            part: signed_component(selected[1], raw, expected, mask, selected[0])
            for part, mask in masks.items() if mask.sum() >= 64
        }
    board = {"13": pool["13"]["authored"], "split axes": images["authored"]["split"],
             "ideal chroma": images["authored"]["ideal-chroma"], "ideal luma": images["authored"]["ideal-luma"],
             "expected": expected}
    result = {"components": output, "bounds": floors, "photos": assets,
              "chroma_sources": picks, "gamut_limited_fraction": clipped}
    return result, board


def run(base, out, reverse):
    start = monotonic()
    out.mkdir()
    archives = {key: read_archive(base, key) for key in ARCHIVES}
    refs = dict(reference_pairs(base))
    cases, panels = {}, {}
    for name, source, edited, baseline, regions, known in sorted(cohort(base), key=lambda row: row[0], reverse=reverse):
        wanted = finish_spatial(source, edited, STRENGTH)
        pool = archive_outputs(base, name, source, refs[name], baseline, archives)
        pool.update(optional_dlut(name, refs[name], archives["dlut"], source.shape))
        cases[name], panels[name] = analyze(out, name, source, wanted, pool, regions)
        cases[name]["known_reference_pair"] = score((source, known), source, wanted, regions)["passed"]
    json_to(out / "evidence.json", {"cases": cases, "board": panel(out / "compare.png", dict(sorted(panels.items()))),
                                   "archive_identities": ARCHIVES, "luma_weights": LUMA.tolist()})
    print(f"Completed in {monotonic() - start:.2f} seconds", flush=True)


if __name__ == "__main__":
    parser = ArgumentParser(description=__doc__)
    parser.add_argument("base", type=Path)
    parser.add_argument("output", type=Path)
    parser.add_argument("--reverse", action="store_true")
    args = parser.parse_args()
    run(args.base, args.output, args.reverse)
