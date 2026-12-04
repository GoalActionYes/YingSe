"""Compare global RGB and opponent-chroma lookup bounds in fixed light/edit pairs."""

from argparse import ArgumentParser
from pathlib import Path

import numpy as np
from scipy.ndimage import maximum_filter, minimum_filter

from capacity_audit import rgb_collision_floor
from probe_global_warm_light_look_overlap import cohorts
from probe_target_mirror_chroma import checked_json, checked_rgb, digest, json_to, panel, save


PROTOCOL = Path(__file__).with_name("matched-lamp-chroma-floor-protocol.md")
COMMON_RECEIPT = "023beb1e8273565b1c6e26808badcbb40abdde93358a6de78a40593114bce252"
KINGSTON_RECEIPT = "33a4a68c4eae80281117626a927e9efaddfe372ce2e486f6179124945dabaefe"
ROLES = ("base-off", "captured-off", "base-on")


def scenes(base):
    shared = base / "shared-warm-look-shading-bend-a"
    archive = checked_json(shared / "inputs.json", COMMON_RECEIPT)
    for family, data in cohorts(base).items():
        directory = shared / "inputs" / family / "png"
        frames = {role: checked_rgb(directory / f"{role}.png", archive[family]["png"][role]["input"])
                  for role in ROLES}
        yield family, frames, data[1]
    directory = base / "mit-complete-lamp-20261205-a"
    receipt = checked_json(directory / "screen.json", KINGSTON_RECEIPT)
    name = "kingston_dining10"
    label = receipt["chosen"][name][-1]
    stored = receipt["scenes"][name]["frames"]
    frames = {role: checked_rgb(directory / "source" / label / f"{role}.png", stored[role]) for role in ROLES}
    regions = {}
    for zone, (x0, y0, x1, y1) in receipt["boxes"][name].items():
        mask = np.zeros(frames["base-off"].shape[:2], dtype=bool)
        mask[y0:y1, x0:x1] = True
        regions[zone] = mask
    yield "kingston", frames, regions


def inverse_keys(source):
    rgb = source.astype(np.uint32)
    codes = rgb @ np.array((65536, 256, 1), dtype=np.uint32)
    _, inverse, counts = np.unique(codes, return_inverse=True, return_counts=True)
    starts = np.r_[0, np.cumsum(counts)[:-1]]
    return inverse, starts + (counts - 1) // 2, starts + counts // 2


def predict(keys, truth):
    inverse, low, high = keys
    output = np.empty_like(truth, dtype=np.float64)
    for channel, values in enumerate(truth.T):
        sorted_values = values[np.lexsort((values, inverse))]
        output[:, channel] = (.5 * (sorted_values[low].astype(float) + sorted_values[high]))[inverse]
    return output


def opponent(rgb):
    values = rgb.astype(np.int16)
    return values[:, (0, 2)] - values[:, 1:2]


def chroma_floor(predicted, wanted):
    return float(np.abs(predicted - wanted).mean())


def compare(source, truth, mask):
    original, desired = source[mask], truth[mask]
    if len(original) < 256:
        return {"pixels": len(original)}, None
    info = rgb_collision_floor(original[:, None], desired[:, None])
    keys = inverse_keys(original)
    goal = opponent(desired)
    mapped = predict(keys, desired)
    color = chroma_floor(predict(keys, goal), goal)
    if abs(np.abs(mapped-desired).mean() - info["minimum_mae"]) > 1e-12:
        raise ValueError("Global RGB median witness differs from the existing bound")
    return {"pixels": len(original), "whole_lookup_rgb8": info["minimum_mae"], "exact_colour_groups": info["unique_keys"],
            "repeated_colour_pixel_fraction": info["repeated_pixel_fraction"], "opponent_mae": color,
            "rgb8_floor_from_opponent": color / 3}, np.rint(mapped).astype(np.uint8)


def smooth_locus(frames):
    smooth = []
    for rgb in frames:
        upper = maximum_filter(rgb, size=(3, 3, 1), mode="nearest")
        lower = minimum_filter(rgb, size=(3, 3, 1), mode="nearest")
        smooth.append(np.all(upper - lower <= 6, axis=-1))
    return np.logical_and.reduce(smooth)


def run(base, out, reverse):
    out.mkdir()
    report = {}
    for family, frames, areas in sorted(scenes(base), key=lambda row: row[0], reverse=reverse):
        origin = frames["base-off"]
        targets = {"physical": frames["captured-off"], "edit": frames["base-on"]}
        usable = np.logical_and.reduce([np.all((rgb >= 16) & (rgb <= 239), axis=-1) for rgb in frames.values()])
        quiet = usable & smooth_locus(frames.values())
        results, board = {}, {}
        folder = out / family
        folder.mkdir()
        for mode, rendered in targets.items():
            values, lookup = compare(origin, rendered, usable)
            if lookup is None:
                raise ValueError("No common usable reference colours")
            witness = origin.copy()
            witness[usable] = lookup
            quiet_values, _ = compare(origin, rendered, quiet)
            halves = []
            for vertical in (slice(0, origin.shape[0]//2), slice(origin.shape[0]//2, None)):
                row, _ = compare(origin[vertical], rendered[vertical], quiet[vertical])
                halves.append(row)
            floor = (sum(row["pixels"] * row["opponent_mae"] for row in halves) / quiet.sum()
                     if all("opponent_mae" in row for row in halves) else None)
            results[mode] = {"usable": values, "smooth": quiet_values, "smooth_split_opponent_mae": floor,
                             "regions": {name: compare(origin, rendered, mask & usable)[0]
                                         for name, mask in sorted(areas.items())},
                             "witness_sha256": save(folder / f"{mode}-rgb-lookup.png", witness)}
            if mode == "edit" and any(values["whole_lookup_rgb8"] > 0 for values in (
                results[mode]["usable"], results[mode]["smooth"]
            ) if "whole_lookup_rgb8" in values):
                raise ValueError("The fixed full-image LUT should give the same output for an identical RGB input")
            residual = np.clip(np.abs(witness.astype(np.int16)-rendered) * 5, 0, 255).astype(np.uint8)
            residual[~usable] = 0
            board[mode] = {"reference": origin, "observed": rendered, "optimal global": witness,
                           "residual x5": residual, "smooth support": np.repeat((quiet * 255).astype(np.uint8)[..., None], 3, axis=2)}
        report[family] = {"total_pixels": int(usable.size), "usable_pixels": int(usable.sum()),
                          "quiet_pixels": int(quiet.sum()), "bounds": results,
                          "board_sha256": panel(folder / "compare.png", board)}
        print(family, {key: val["smooth"] for key, val in results.items()}, flush=True)
    json_to(out / "results.json", {"reference_receipts": [COMMON_RECEIPT, KINGSTON_RECEIPT],
                                  "protocol_sha256": digest(PROTOCOL), "source_sha256": digest(Path(__file__)),
                                  "scenes": dict(sorted(report.items()))})


if __name__ == "__main__":
    parser = ArgumentParser(description=__doc__)
    parser.add_argument("base", type=Path)
    parser.add_argument("out", type=Path)
    parser.add_argument("--reverse", action="store_true")
    run(**vars(parser.parse_args()))
