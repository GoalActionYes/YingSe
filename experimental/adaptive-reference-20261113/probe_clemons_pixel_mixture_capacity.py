"""Offline optimistic pixel-colour mixture of fixed Clemons development exports."""

from argparse import ArgumentParser
from itertools import combinations
import json
from pathlib import Path
from time import monotonic

import numpy as np
from PIL import Image, ImageDraw

from probe_clemons_render_selection_bound import ARMS, REGIONS_REPORT, archives, load_target
from probe_reference_relative_cast import json_from
from verify_clemons_frontal_warmth import BOUNDS, WEIGHTS, crop, digest, project_color, strength_mix


BLOCK = 65_536
CPU_LIMIT_SECONDS = 240


def dot(a, b):
    return np.einsum("ij,ij->i", a, b)


def ratio(numerator, denominator):
    result = np.zeros_like(numerator)
    np.divide(numerator, denominator, out=result, where=denominator != 0)
    return result


def closest_mixture(vertices, wanted):
    """Project N target colours onto N convex hulls of four RGB points."""
    vertices = np.asarray(vertices, dtype=np.float64)
    wanted = np.asarray(wanted, dtype=np.float64)
    best = vertices[0].copy()
    best_error = dot(best - wanted, best - wanted)

    def consider(proposal, valid=True):
        difference = proposal - wanted
        error = dot(difference, difference)
        update = valid & (error < best_error)
        best_error[update] = error[update]
        best[update] = proposal[update]

    for start, end in combinations(vertices, 2):
        edge = end - start
        weight = np.clip(ratio(dot(edge, wanted - start), dot(edge, edge)), 0, 1)
        consider(start + weight[:, None] * edge)
        # A repeated pair has no edge direction, so also keep its endpoint.
        consider(end)

    for start, second, third in combinations(vertices, 3):
        a, b = second - start, third - start
        residual = wanted - start
        aa, ab, bb = dot(a, a), dot(a, b), dot(b, b)
        ra, rb = dot(residual, a), dot(residual, b)
        det = aa * bb - ab * ab
        u = ratio(ra * bb - rb * ab, det)
        v = ratio(rb * aa - ra * ab, det)
        valid = (det > 0) & (u >= 0) & (v >= 0) & (u + v <= 1)
        consider(start + u[:, None] * a + v[:, None] * b, valid)

    start, second, third, fourth = vertices
    a, b, c = second - start, third - start, fourth - start
    residual = wanted - start
    cross_bc, cross_ca, cross_ab = np.cross(b, c), np.cross(c, a), np.cross(a, b)
    det = dot(a, cross_bc)
    u = ratio(dot(residual, cross_bc), det)
    v = ratio(dot(residual, cross_ca), det)
    w = ratio(dot(residual, cross_ab), det)
    interior = (det != 0) & (u >= 0) & (v >= 0) & (w >= 0) & (u + v + w <= 1)
    best[interior] = wanted[interior]
    return best


def validate_projection():
    simplex = [[0, 0, 0], [30, 0, 0], [0, 30, 0], [0, 0, 30]]
    cases = np.array([simplex, simplex, simplex, simplex,
                      [simplex[0], simplex[1], simplex[0], simplex[1]]])
    wanted = np.array([[4, 5, 6], [-6, 12, 11], [-3, -5, 12], [-2, -15, -1], [17, 12, 2]])
    exact = [[4, 5, 6], [0, 12, 11], [0, 0, 12], [0, 0, 0], [17, 0, 0]]
    np.testing.assert_allclose(closest_mixture(cases.transpose(1, 0, 2), wanted), exact, atol=1e-10)


def render(frames, desired):
    sources = [image.reshape(-1, 3) for image in frames]
    goals = desired.reshape(-1, 3)
    output = np.empty_like(goals, dtype=np.uint8)
    for start in range(0, goals.shape[0], BLOCK):
        region = slice(start, start + BLOCK)
        best = closest_mixture(np.stack([image[region] for image in sources]), goals[region])
        output[region] = np.rint(np.clip(best, 0, 255)).astype(np.uint8)
    return output.reshape(desired.shape)


def colour_projection_limit(before, wanted, frames):
    denom = float(np.vdot(wanted, wanted))
    if np.abs(wanted).mean() < 1:
        return None
    coefficients = -wanted.sum(axis=-1, keepdims=True) * (WEIGHTS / 10000.)
    coefficients[..., (0, 2)] += wanted
    choices = np.stack([((frame - before) * coefficients).sum(axis=-1) for frame in frames])
    rounding_slack = .5 * np.abs(coefficients).sum()
    return float((choices.max(axis=0).sum() + rounding_slack) / denom)


def region_metrics(before, expected, on, off):
    desired = project_color(expected - before)
    actual = project_color(on - off)
    meaningful = np.abs(desired).mean() >= 1.
    projection = float(np.vdot(actual, desired) / np.vdot(desired, desired)) if meaningful else None
    response_error = float(np.abs(actual - desired).mean())
    on_error = float(np.abs(on - expected).mean())
    off_error = float(np.abs(off - before).mean())
    return dict(
        projection=projection, chroma_response_mae=response_error,
        on_rgb8_mae=on_error, off_rgb8_mae=off_error,
        passed=(projection is not None and .75 <= projection <= 1.25
                and max(response_error, on_error, off_error) <= 3.),
    )


def make_panel(path, group, case, originals, title):
    names = ("Target / off", "13 / on", "Pixel mixture / offline", "Expected / offline")
    board = Image.new("RGB", (4 * 320, 286), "#202020")
    draw = ImageDraw.Draw(board)
    draw.text((8, 5), f"{title} / Clemons {group} / {case}", fill="white")
    for i, (name, value) in enumerate(zip(names, originals, strict=True)):
        image = Image.fromarray(value.astype(np.uint8))
        image.thumbnail((320, 240))
        draw.text((i * 320 + 8, 25), name, fill="white")
        board.paste(image, (i * 320 + (320 - image.width) // 2, 46))
    board.save(path)


def score_group(folder, target, group, before, images, bounds, zones, keys, deadline):
    expected = strength_mix(before)
    folder.mkdir(parents=True)
    rows = {}
    valid = {zone: np.ones(crop(before, target, zone, bounds).shape[:2], dtype=bool) for zone in zones}
    for i, key in enumerate(keys):
        arms = [images[f"{key}-on"][name] for name in ARMS]
        old_on, old_off = (images[f"{key}-{state}"]["13"] for state in ("on", "off"))
        new = render(arms, expected).astype(np.int32)
        half_on = np.rint((old_on + before) / 2.).astype(np.int32)
        half_off = np.rint((old_off + before) / 2.).astype(np.int32)
        outputs = {"13": (old_on, old_off), "13_half": (half_on, half_off), "oracle": (new, before)}
        png = folder / f"{key}-on.png"
        Image.fromarray(new.astype(np.uint8)).save(png, compress_level=3)
        if i == 0:
            make_panel(folder / "compare.png", group, key, (before, old_on, new, expected), target)
        row = {"oracle_png_sha256": digest(png), "methods": {}, "projection_upper_bound": {}}
        for method, (on, off) in outputs.items():
            row["methods"][method] = {
                "whole_on_rgb8_mae": float(np.abs(on - expected).mean()),
                "zones": {},
            }
        for zone in zones:
            box = crop(before, target, zone, bounds)
            reference = crop(expected, target, zone, bounds)
            required = project_color(reference - box)
            box_arms = [crop(frame, target, zone, bounds) for frame in arms]
            row["projection_upper_bound"][zone] = colour_projection_limit(box, required, box_arms)
            for method, (on, off) in outputs.items():
                on_zone, off_zone = (crop(frame, target, zone, bounds) for frame in (on, off))
                row["methods"][method]["zones"][zone] = region_metrics(box, reference, on_zone, off_zone)
            for image in (box, crop(new, target, zone, bounds)):
                valid[zone] &= ((image >= 16) & (image <= 239)).all(axis=-1)
        rows[key] = row
        if monotonic() > deadline:
            raise TimeoutError("Clemons pixel mixture exceeded the frozen run budget")

    coverage = {zone: float(value.mean()) for zone, value in valid.items()}
    passes = {
        key: (
            row["methods"]["oracle"]["whole_on_rgb8_mae"] <= 3.
            and all(zone["passed"] for zone in row["methods"]["oracle"]["zones"].values())
        )
        for key, row in rows.items()
    }
    return {
        "cases": rows, "common_coverage": coverage, "oracle_case_passes": passes,
        "whole_group_pass": all(passes.values()) and min(coverage.values()) >= .5,
    }


def run(base, destination):
    deadline = monotonic() + CPU_LIMIT_SECONDS
    validate_projection()
    capture, factor, old, exports, new, _ = archives(base)
    bounds = json_from(BOUNDS, REGIONS_REPORT)
    destination.mkdir()
    result = {"purpose": "offline capacity with perfect off-state preservation", "arms": ARMS, "targets": {}}
    for target in ("gros", "linus"):
        groups = {}
        for group, region_records in old["scores"][target].items():
            keys = sorted(key for key in old["inputs"] if key.startswith(group + "-"))
            if len(keys) != 5:
                raise ValueError(f"Expected five lighting states for {group}")
            registered = {key: old["inputs"][key] for key in keys}
            before, _, images = load_target(base, capture, factor, exports, new, registered, target)
            groups[group] = score_group(
                destination / target / group, target, group, before, images, bounds,
                tuple(region_records["13"]), keys, deadline,
            )
            del images
        result["targets"][target] = groups
    with (destination / "report.json").open("x", encoding="utf-8", newline="\n") as file:
        json.dump(result, file, indent=2, allow_nan=False)
        file.write("\n")


if __name__ == "__main__":
    parser = ArgumentParser(description=__doc__)
    parser.add_argument("base", type=Path)
    parser.add_argument("output", type=Path)
    args = parser.parse_args()
    run(args.base, args.output)
