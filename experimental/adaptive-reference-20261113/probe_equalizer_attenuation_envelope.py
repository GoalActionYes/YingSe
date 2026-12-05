"""Bound the effect of local attenuation of four real two-image exports."""

from argparse import ArgumentParser
from pathlib import Path
from time import monotonic
import json

import numpy as np

from audit_synclight_existing_direction import optimum
from probe_darktable_info_balance import output_metrics
from probe_equalizer_hue_replay import SOURCE, regions_for
from probe_target_mirror_chroma import checked_json, checked_rgb, digest, panel, save


PACKAGE = Path(__file__).with_name("equalizer-attenuation-envelope-protocol.md")


def limiting_responses(original, existing, expected):
    anchor, grade, truth = (frame.astype(np.int16) for frame in (original, existing, expected))
    direction = grade - anchor
    desired = truth - anchor
    limit = np.ones(anchor.shape[:2])
    fraction, cost = optimum(direction, desired, limit)
    shared = np.rint(anchor + fraction[..., None] * direction).astype(np.uint8)
    low, high = np.minimum(anchor, grade), np.maximum(anchor, grade)
    separated = np.clip(truth, low, high)
    np.testing.assert_array_equal(shared, np.clip(shared, low, high))
    shared_dot = np.sum(direction.astype(np.int32) * desired, axis=-1)
    channel_dot = direction.astype(np.int32) * desired
    return {
        "pixel": (shared, cost / 3, np.maximum(shared_dot, 0), .5),
        "channel": (separated.astype(np.uint8), np.abs(separated - truth).mean(axis=-1),
                    np.maximum(channel_dot, 0).sum(axis=-1), 0.),
    }


def region_limits(desired, mask, error, max_dot, rounding):
    selected = desired[mask].astype(np.int64)
    lower_mae = max(0., float(error[mask].mean()) - rounding)
    upper_projection = None
    if np.abs(selected).mean() >= 1.:
        slack = rounding * np.abs(selected).sum()
        upper_projection = float((max_dot[mask].sum() + slack) / np.square(selected).sum())
    return {
        "minimum_rgb8_mae": lower_mae,
        "maximum_projection": upper_projection,
        "impossible": lower_mae > 3. or (upper_projection is not None and upper_projection < .75),
    }


def controls():
    before = np.array([[[90, 100, 110], [100, 100, 100], [120, 120, 120]]], dtype=np.uint8)
    existing = np.array([[[100, 110, 120], [110, 90, 110], [120, 120, 120]]], dtype=np.uint8)
    answer = np.array([[[95, 105, 115], [105, 105, 115], [122, 120, 110]]], dtype=np.uint8)
    branches = limiting_responses(before, existing, answer)
    np.testing.assert_array_equal(branches["pixel"][0][0, 0], answer[0, 0])
    np.testing.assert_array_equal(branches["channel"][0], [[[95, 105, 115], [105, 100, 110], [120, 120, 120]]])
    np.testing.assert_array_equal(limiting_responses(before, before, answer)["pixel"][0], before)


def run(source, out, reverse):
    start = monotonic()
    receipt = checked_json(source / "results.json", SOURCE)
    controls()
    out.mkdir()
    records, boards = {}, {}
    for key in sorted(receipt["scores"], reverse=reverse):
        target, _ = key.split("-from-")
        known = receipt["scores"][key]
        original = checked_rgb(source / "native" / f"{target}-off.png", receipt["native"][f"{target}-off"]["sha256"])
        expected = checked_rgb(source / "comparisons" / key / "expected.png", known["expected"])
        baselines = {}
        for state in ("off", "on"):
            filename = source / "13" / "cases" / key / f"{state}.png"
            baselines[state] = checked_rgb(filename, digest(filename))
        areas = regions_for(target, original, expected)
        native_scores = output_metrics(original, expected, baselines, areas)
        if native_scores != known["metrics"]["13"]:
            raise ValueError(f"Archived baseline scores changed: {key}")
        branches = limiting_responses(original, baselines["on"], expected)
        desired = expected.astype(np.int16) - original
        results = {}
        for arm, (frame, error, max_dot, rounding) in branches.items():
            result = output_metrics(original, expected, {"off": original, "on": frame}, areas)
            results[arm] = {
                "scores": result,
                "limits": {name: region_limits(desired, areas[name], error, max_dot, rounding)
                           for name in result["passing_regions"]},
                "sha256": save(out / f"{key}-{arm}.png", frame),
            }
        records[key] = {"arms": results, "baseline_sha256": {
            state: digest(source / "13" / "cases" / key / f"{state}.png") for state in baselines
        }}
        boards[key] = {"13": baselines["on"], "pixel attenuation": branches["pixel"][0],
                       "channel attenuation": branches["channel"][0], "native": expected}
        print(key, {arm: (data["scores"]["joint"], [region for region, item in data["limits"].items()
                                                    if item["impossible"]])
                    for arm, data in results.items()}, flush=True)
        if monotonic() - start > 120:
            raise TimeoutError("Development budget exhausted")
    report = {"source_sha256": SOURCE, "protocol_sha256": digest(PACKAGE), "probe_sha256": digest(Path(__file__)),
              "board_sha256": panel(out / "compare.png", dict(sorted(boards.items()))),
              "cases": records, "synthetic_controls": True}
    (out / "results.json").write_text(json.dumps(report, indent=2, sort_keys=True, allow_nan=False) + "\n",
                                      encoding="utf-8")
    print(f"Trial {monotonic() - start:.2f}s", flush=True)


if __name__ == "__main__":
    parser = ArgumentParser(description=__doc__)
    parser.add_argument("source", type=Path)
    parser.add_argument("out", type=Path)
    parser.add_argument("--reverse", action="store_true")
    run(**vars(parser.parse_args()))
