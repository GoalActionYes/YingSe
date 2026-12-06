"""Prove lower bounds when all RGB channels share the same mixture weights."""

from argparse import ArgumentParser
from itertools import product
from pathlib import Path
from time import monotonic

import numpy as np

from probe_authored_output_envelope import ARCHIVES, PHASES, archive_outputs, optional_dlut, read_archive
from probe_authored_portrait_axis_limits import cohort
from probe_canon_authored_cross_scene import reference_pairs
from probe_target_mirror_chroma import json_to, panel
from probe_warmth_development_workbench import STRENGTH
from spatial_render import finish_spatial


DIRECTIONS = tuple(point for point in product((-1, 0, 1), repeat=3) if any(point))


def project(rgb, direction):
    return rgb[..., 0] * direction[0] + rgb[..., 1] * direction[1] + rgb[..., 2] * direction[2]


def support_bound(choices, want, rounding_events):
    low, high = choices.min(axis=0), choices.max(axis=0)
    # Integer box endpoints survive one rounding, but a difference has two roundings.
    room = rounding_events // 2
    box = np.abs(want - np.clip(want, low - room, high + room)).sum(axis=-1)
    bound = box.copy()
    for direction in DIRECTIONS:
        # The projected error is integer, so the maximum integer rounding saving is floored.
        allowance = sum(abs(value) for value in direction) * rounding_events // 2
        outside = project(want, direction) - project(choices, direction).max(axis=0) - allowance
        np.maximum(bound, outside, out=bound)
    return bound, box


def domains(frames, original, expected):
    before, after = (np.array([row[phase] for row in frames.values()], dtype=np.int16) for phase in PHASES)
    off, on = original.astype(np.int16), expected.astype(np.int16)
    return {"off": (before, off), "on": (after, on), "linked-change": (after - before, on - off)}


def pool_report(frames, original, expected, masks):
    scores, pictures = {}, {}
    for name, (possible, desired) in domains(frames, original, expected).items():
        bound, box = support_bound(possible, desired, 2 if name == "linked-change" else 1)
        scores[name] = {area: {"box": float(box[mask].mean() / 3), "common_weights": float(bound[mask].mean() / 3),
                               "pixels_above_three": int((bound[mask] > 9).sum()), "support_pixels": int(mask.sum())}
                        for area, mask in masks.items() if mask.sum() >= 64}
        if name == "on":
            gray = np.rint(expected.astype(np.float32).mean(axis=-1) * .45).astype(np.uint8)
            picture = np.repeat(gray[..., None], 3, axis=-1)
            picture[bound > 9] = [239, 99, 72]
            pictures.update({"desired": expected, "bound above 3 in red": picture})
    return scores, pictures


def run(base, out, reverse):
    start = monotonic()
    out.mkdir()
    archives = {key: read_archive(base, key) for key in ARCHIVES}
    references = dict(reference_pairs(base))
    scores, boards = {}, {}
    for name, original, edited, baseline, regions, _ in sorted(cohort(base), key=lambda row: row[0], reverse=reverse):
        expected = finish_spatial(original, edited, STRENGTH)
        primary = archive_outputs(base, name, original, references[name], baseline, archives)
        common, board = pool_report(primary, original, expected, regions)
        optional = optional_dlut(name, references[name], archives["dlut"], original.shape)
        expanded = pool_report({**primary, **optional}, original, expected, regions)[0] if optional else None
        scores[name] = {"common": common, "supplemented": expanded}
        boards[name] = board
    json_to(out / "evidence.json", {"cases": scores, "probe_directions": DIRECTIONS,
                                   "compare_sha256": panel(out / "compare.png", dict(sorted(boards.items())))})
    print(f"Completed the support comparison in {monotonic() - start:.2f} seconds", flush=True)


if __name__ == "__main__":
    parser = ArgumentParser(description=__doc__)
    parser.add_argument("base", type=Path)
    parser.add_argument("output", type=Path)
    parser.add_argument("--reverse", action="store_true")
    args = parser.parse_args()
    run(args.base, args.output, args.reverse)
