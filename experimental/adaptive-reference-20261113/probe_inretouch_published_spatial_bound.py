"""Bound same-color edits with and without a fixed image position."""

from argparse import ArgumentParser
from io import BytesIO
from pathlib import Path
from time import monotonic

import cv2
import numpy as np
from PIL import Image

from probe_s24_secondary_light_rgb_bound import fit, held_blocks, save_capacity, select, synthetic_check
from probe_shared_look_rgb_bound import encode, mae, score
from probe_target_mirror_chroma import checked_json, checked_rgb, digest, json_to, panel, save
from spatial_render import finish_spatial


PARENT = "d2ee780c5bc74bdadedae3cf255541020bf77c210fe15d4d2b99295924c37af2"
EXPORTS = "8d8e3fde82d46310e6b4e330b10816ff9e6d87628a3afb5e7f6e2daf6c909187"
PROTOCOL = Path(__file__).with_name("inretouch-published-spatial-bound-protocol.md")
STRENGTH = .8
SCENES = ("portrait", "snow")
CONTROLS = ("global", "jpeg_shift", "position")


def load_jpeg(path, row):
    if path.stat().st_size != row["length"] or digest(path) != row["sha256"]:
        raise ValueError(f"Changed Figure 2 asset {path}")
    with Image.open(path) as image:
        if image.format != "JPEG" or image.mode != "RGB" or list(image.size) != row["size"]:
            raise ValueError(f"Unexpected Figure 2 image {path}")
        return np.array(image)


def center(shape):
    height, width = shape[:2]
    y, x = np.ogrid[:height, :width]
    return ((x + .5) * (2 / width) - 1) ** 2 + ((y + .5) * (2 / height) - 1) ** 2 <= .56 ** 2


def smooth_inside(original):
    spread = cv2.morphologyEx(original, cv2.MORPH_GRADIENT, np.ones((3, 3), np.uint8))
    inner = np.zeros(original.shape[:2], bool)
    inner[16:-16, 16:-16] = (spread[16:-16, 16:-16].max(axis=2) <= 12)
    return inner


def controls(original, central):
    by_color = np.clip(np.rint(original * .90 + np.array([17, 7, 2])), 0, 255).astype(np.uint8)
    dx, dy = (.5, 0) if original.shape[1] > original.shape[0] else (0, .5)
    matrix = np.array([[1, 0, dx], [0, 1, dy]], dtype=np.float32)
    shifted = cv2.warpAffine(by_color, matrix, original.shape[1::-1], flags=cv2.INTER_LINEAR,
                             borderMode=cv2.BORDER_REFLECT_101)
    with BytesIO() as data:
        Image.fromarray(shifted).save(data, format="JPEG", quality=85, subsampling=2)
        data.seek(0)
        with Image.open(data) as image:
            compressed = np.array(image)
    with_position = np.clip(by_color.astype(np.int16) - 10 * (~central)[..., None], 0, 255).astype(np.uint8)
    return {"global": by_color, "jpeg_shift": compressed, "position": with_position}


def summary(original, expected, outputs, areas):
    return {name: {region: score(image, original, expected, mask) for region, mask in areas.items()}
            for name, image in outputs.items()}


def smooth_fit(original, expected, zones, usable):
    packed = encode(original)
    by_area = [zone & usable for zone in zones]
    keys = [packed[mask.ravel()] for mask in by_area]
    colors = [expected[mask] for mask in by_area]
    global_fit, regional = fit(keys, colors)
    global_errors = [mae(select(global_fit, values), target) for values, target in zip(keys, colors, strict=True)]
    spatial_errors = [mae(select(table, values), target)
                      for table, values, target in zip(regional, keys, colors, strict=True)]
    return {"global": global_errors, "regional": spatial_errors,
            "improvement": float(np.mean(np.subtract(global_errors, spatial_errors))),
            "coverage": [float(part.sum() / zone.sum()) for part, zone in zip(by_area, zones, strict=True)]}


def evaluate(original, expected, central, usable, original_areas, baseline):
    outer = ~central
    frames, shared = save_capacity(original, expected, central, outer)
    areas = {"center": central, "outer": outer, **original_areas}
    scored = summary(original, expected, {**baseline, **frames}, areas)
    global_zone = [scored["global"][region]["mae"] for region in ("center", "outer")]
    spatial_zone = [scored["regional"][region]["mae"] for region in ("center", "outer")]
    lower = float(np.mean(global_zone))
    verdict = "attainable" if max(global_zone) <= 3 else "excluded" if lower > 3 else "undecided"
    return frames, {
        "global_equal_zone_lower_bound": lower,
        "regional_equal_zone_mae": float(np.mean(spatial_zone)),
        "equal_zone_improvement": float(np.mean(np.subtract(global_zone, spatial_zone))),
        "verdict": verdict, "shared": shared, "scores": scored,
        "held": held_blocks(original, expected, central, outer),
        "smooth": smooth_fit(original, expected, (central, outer), usable),
    }


def run(base, output, reverse):
    started = monotonic()
    if hasattr(cv2, "setNumThreads"):
        cv2.setNumThreads(2)
    synthetic_check()
    run_dir = base / "inretouch-published-grid-run-a"
    source = base / "inretouch-published-grid-source-a"
    earlier = checked_json(run_dir / "results.json", PARENT)
    receipt = checked_json(run_dir / "render-receipt.json", EXPORTS)["workbench"]
    if earlier["strength"] != STRENGTH:
        raise ValueError("Changed authored strength")
    records = {row["file"]: row for row in earlier["sources"]}
    output.mkdir()
    decisions, tests, boards = {}, {}, {}
    scenes = reversed(SCENES) if reverse else SCENES
    for name in scenes:
        filename = f"{name}-natural.jpg"
        original = load_jpeg(source / filename, records[filename])
        central = center(original.shape)
        smooth = smooth_inside(original)
        with np.load(run_dir / f"{name}-areas.npz", allow_pickle=False) as document:
            areas = {label: document[label] for label in document.files}
        tests[name] = {}
        for label, transformed in controls(original, central).items():
            expected = finish_spatial(original, transformed, STRENGTH)
            frames, row = evaluate(original, expected, central, smooth, {"whole": areas["whole"]}, {})
            if label == "global" and not np.array_equal(frames["global"], expected):
                raise AssertionError("Lossless global response must exactly replay")
            if label == "position" and (row["equal_zone_improvement"] <= 0 or not np.array_equal(frames["regional"], expected)):
                raise AssertionError("Position control must show a gain and exact recovery")
            tests[name][label] = row
        cases = sorted((key for key in earlier["scores"] if key.startswith(name + "-")), reverse=reverse)
        for key in cases:
            filename = f"{key}.jpg"
            expected = finish_spatial(original, load_jpeg(source / filename, records[filename]), STRENGTH)
            with Image.open(run_dir / f"{key}-published-80.png") as image:
                np.testing.assert_array_equal(expected, np.asarray(image))
            style = key.split("-")[1]
            old = {label: checked_rgb(run_dir / label / "cases" / name / f"{style}.png",
                                      receipt[label]["outputs"][name][style]["output"])
                   for label in ("stable", "13")}
            half = finish_spatial(original, old["13"], .5)
            frames, row = evaluate(original, expected, central, smooth, areas, {**old, "half": half, "original": original})
            row["gain_above_jpeg_shift"] = row["equal_zone_improvement"] - tests[name]["jpeg_shift"]["equal_zone_improvement"]
            row["beyond_jpeg_shift"] = row["gain_above_jpeg_shift"] >= .50
            row["artifacts"] = {label: save(output / f"{key}-{label}.png", image)
                                for label, image in frames.items()}
            decisions[key] = row
            boards[key] = {"original": original, "13": old["13"], "published": expected,
                           "global": frames["global"], "position": frames["regional"]}
            print(f"{key}: {row['verdict']}, bound {row['global_equal_zone_lower_bound']:.3f}, "
                  f"position gain {row['equal_zone_improvement']:.3f}, "
                  f"held {row['held']['repeatable']}, excess {row['gain_above_jpeg_shift']:.3f}", flush=True)
    for name in SCENES:
        if set(tests[name]) != set(CONTROLS):
            raise ValueError("Missing technical control")
    if set(decisions) != set(earlier["scores"]):
        raise ValueError("Some eligible published edits are missing")
    if monotonic() - started > 180:
        raise TimeoutError("One pass exceeded its CPU budget")
    panel_sha = panel(output / "compare.png", dict(sorted(boards.items())))
    json_to(output / "results.json", {
        "protocol": digest(PROTOCOL), "parent": PARENT, "exports": EXPORTS,
        "cases": dict(sorted(decisions.items())), "controls": dict(sorted(tests.items())), "panel": panel_sha,
    })
    print(f"Elapsed {monotonic() - started:.2f}s", flush=True)


if __name__ == "__main__":
    cli = ArgumentParser(description=__doc__)
    cli.add_argument("base", type=Path)
    cli.add_argument("output", type=Path)
    cli.add_argument("--reverse", action="store_true")
    args = cli.parse_args()
    run(args.base, args.output, args.reverse)
