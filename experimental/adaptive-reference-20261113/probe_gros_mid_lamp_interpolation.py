"""Validate an interpolation of real low/high lamp captures on the recorded middle frame."""

from argparse import ArgumentParser
from itertools import combinations
import json
from pathlib import Path
from time import monotonic

import cv2
import numpy as np

from probe_gros_complete_lamp_screen import (
    ARCHIVED_RECEIPT_SHA, ARCHIVED_SUBJECTS, FACES, FOLDER, REGIONS_HASH, alignment, crop, load_group,
)
from probe_target_mirror_chroma import checked_json, digest, json_to, panel, save


HERE = Path(__file__).resolve().parent
PROTOCOL = HERE / "gros-mid-lamp-interpolation-protocol.md"
REGIONS = HERE / "gros-local-editor-cross-regions.json"
LEVELS = ("low", "medium", "high")


def linear(rgb):
    value = np.asarray(rgb, dtype=np.float64) / 255
    return np.where(value <= .04045, value / 12.92, ((value + .055) / 1.055) ** 2.4)


def encoded(rgb):
    value = np.clip(rgb, 0, 1)
    return 255 * np.where(value <= .0031308, 12.92 * value, 1.055 * value ** (1 / 2.4) - .055)


def middle(low, high, fraction):
    return np.rint(encoded(low + (high - low) * fraction)).astype(np.uint8)


def screen_weight(low, mid, high):
    measured = [np.median(patch.reshape(-1, 3), axis=0) for patch in (low, mid, high)]
    change = measured[2] - measured[0]
    power = change @ change
    if power <= 1e-8:
        raise ValueError("White screen has insufficient variation for calibration")
    return float(np.clip(((measured[1] - measured[0]) @ change) / power, 0, 1))


def measure(output, reference):
    residual = np.median(output.reshape(-1, 3), axis=0) - np.median(reference.reshape(-1, 3), axis=0)
    return {"median_rgb_delta": residual.tolist(), "median_rgb_mae": float(np.abs(residual).mean()),
            "pixel_rgb_mae_descriptive": float(np.abs(output.astype(np.int16) - reference).mean())}


def regional_grid(patches):
    grid = np.linspace(0, 1, 257)
    desired = np.median(patches["medium"].reshape(-1, 3), axis=0)
    previous = middle(patches["low"], patches["high"], 0).reshape(-1, 3)
    errors = [float(np.abs(np.median(previous, axis=0) - desired).mean())]
    floors = []
    for value in grid[1:]:
        predicted = middle(patches["low"], patches["high"], value).reshape(-1, 3)
        errors.append(float(np.abs(np.median(predicted, axis=0) - desired).mean()))
        # Each channel moves monotonically within an interval, and medians preserve pointwise bounds.
        lower = np.median(np.minimum(previous, predicted), axis=0)
        upper = np.median(np.maximum(previous, predicted), axis=0)
        floors.append(float(np.maximum(np.maximum(lower - desired, desired - upper), 0).mean()))
        previous = predicted
    return np.asarray(errors), grid, np.asarray(floors)


def controls():
    rgb_a = np.array([30, 52, 77], dtype=np.uint8)
    rgb_b = np.array([132, 177, 203], dtype=np.uint8)
    source = np.broadcast_to(rgb_a, (16, 24, 3))
    other = np.broadcast_to(rgb_b, source.shape)
    low, high = linear(source), linear(other)
    desired = middle(low, high, .5)
    assert abs(screen_weight(low, linear(desired), high) - .5) < .01
    np.testing.assert_array_equal(middle(low, low, .5), source)
    np.testing.assert_array_equal(middle(low, high, 1), other)


def prepare(base, part, photos, coords):
    small, captured, identities = load_group(base, part, photos)
    boxes = {**coords["screen"], **{name: coords[str(part)][name] for name in FACES}}
    patches = {level: {area: crop(captured[level], rect) for area, rect in boxes.items()} for level in LEVELS}
    samples = {level: {name: linear(frame) for name, frame in group.items()} for level, group in patches.items()}
    weight = screen_weight(*(samples[level]["screen_left"] for level in LEVELS))
    geometry = {"-".join(pair): alignment(small, patches, *pair) for pair in combinations(LEVELS, 2)}
    return {"images": captured, "parts": patches, "linear": samples, "identities": identities,
            "geometry": geometry, "calibrated_weight": weight, "boxes": boxes}


def evaluate(data, other_weight, out, label):
    images, samples, boxes = (data[name] for name in ("images", "linear", "boxes"))
    low, actual, high = (images[level] for level in LEVELS)
    lo, hi = linear(low), linear(high)
    frames = {"encoded-half": np.rint((low.astype(float) + high) / 2).astype(np.uint8),
              "linear-half": middle(lo, hi, .5),
              "white-screen": middle(lo, hi, data["calibrated_weight"]),
              "held-person": middle(lo, hi, other_weight)}
    hashes = {method: save(out / f"{label}-{method}.png", rgb) for method, rgb in frames.items()}
    board = {"low": low, "predicted": frames["white-screen"], "actual middle": actual,
             "high": high, "other subject weight": frames["held-person"]}
    outcomes = {method: {"whole": measure(rgb, actual),
                         **{area: measure(crop(rgb, rect), crop(actual, rect))
                            for area, rect in boxes.items()}}
                for method, rgb in frames.items()}
    grid_errors, interval_floors = {}, {}
    for area in boxes:
        readings = {level: samples[level][area] for level in LEVELS}
        readings["medium"] = data["parts"]["medium"][area]
        grid_errors[area], fractions, interval_floors[area] = regional_grid(readings)
    closest_by_area = {area: {"fraction": float(fractions[int(np.argmin(values))]),
                              "min_median_mae": float(values.min())} for area, values in grid_errors.items()}
    held_areas = ("screen_right", *FACES)
    worst = np.max([grid_errors[area] for area in held_areas], axis=0)
    index = int(np.argmin(worst))
    return {
        "regions": data["boxes"], "source_sha256": data["identities"], "alignments": data["geometry"],
        "white_screen_fraction": data["calibrated_weight"], "held_person_fraction": other_weight,
        "rendered_sha256": hashes, "outcomes": outcomes, "closest_grid_by_area": closest_by_area,
        "common_interval_floor_rgb8": float(np.max([interval_floors[area] for area in held_areas], axis=0).min()),
        "best_common_grid": {"fraction": float(fractions[index]), "worst_held_area_mae": float(worst[index]),
                             "held_areas": {area: float(grid_errors[area][index]) for area in held_areas}},
        "passes_regional_holdout": all(outcomes["white-screen"][area]["median_rgb_mae"] <= 3
                                       for area in held_areas),
        "passes_pixel_geometry": all(result["passed"] for result in data["geometry"].values()),
    }, board


def run(base, out, reverse):
    start = monotonic()
    cv2.setNumThreads(1)
    controls()
    photos = checked_json(base / FOLDER / "results.json", ARCHIVED_RECEIPT_SHA)["parts"]
    if digest(REGIONS) != REGIONS_HASH:
        raise ValueError("Frozen regions changed")
    coords = json.loads(REGIONS.read_bytes())
    data = {part: prepare(base, part, photos, coords) for part in sorted(ARCHIVED_SUBJECTS, reverse=reverse)}
    out.mkdir()
    cases, figures = {}, {}
    for part, details in data.items():
        other = next(individual for individual in data if individual != part)
        key = f"part-{part}"
        cases[key], figures[key] = evaluate(details, data[other]["calibrated_weight"], out, key)
    json_to(out / "evidence.json", {"protocol_sha256": digest(PROTOCOL),
                                   "source_manifest_sha256": ARCHIVED_RECEIPT_SHA,
                                   "regions_sha256": REGIONS_HASH, "cases": dict(sorted(cases.items())),
                                   "board_sha256": panel(out / "compare.png", dict(sorted(figures.items())))})
    print(f"Completed in {monotonic() - start:.2f} seconds", flush=True)


if __name__ == "__main__":
    parser = ArgumentParser(description=__doc__)
    parser.add_argument("base", type=Path)
    parser.add_argument("output", type=Path)
    parser.add_argument("--reverse", action="store_true")
    args = parser.parse_args()
    run(args.base, args.output, args.reverse)
