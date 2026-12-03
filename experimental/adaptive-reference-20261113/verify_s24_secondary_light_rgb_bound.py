"""Verify both replays from the stored images and recompute the held-block scores."""
from argparse import ArgumentParser
import json
from pathlib import Path

import numpy as np
from PIL import Image

from probe_s24_secondary_light_rgb_bound import SCENES
from probe_target_mirror_chroma import checked_rgb, digest
from verify_shared_look_rgb_bound import verify_map


def read(path):
    return json.loads(path.read_bytes())


def median_from_histogram(values, weights=None):
    channels = (np.bincount(channel, weights=weights, minlength=256) for channel in values.T)
    return [int(np.searchsorted(accumulated, accumulated[-1] / 2, side="left"))
            for accumulated in (hist.cumsum() for hist in channels)]


def split_groups(codes, desired, masks):
    groups = []
    for mask in masks:
        colors = codes[mask]
        order = np.argsort(colors)
        keys, starts, counts = np.unique(colors[order], return_index=True, return_counts=True)
        values = desired[mask][order]
        groups.append({int(key): values[start:start + count]
                       for key, start, count in zip(keys, starts, counts, strict=True) if count >= 8})
    return groups


def verify_held(target, expected, mask, receipt):
    rows = np.arange(target.shape[0])[:, None] // 16
    cols = np.arange(target.shape[1])[None, :] // 16
    first = (rows + cols) % 2 == 0
    codes = target.astype(np.int64) @ [65536, 256, 1]
    selected = (first & ~mask, ~first & ~mask, first & mask, ~first & mask)
    groups = split_groups(codes, expected, selected)
    shared = set.intersection(*(set(group) for group in groups))
    assert len(shared) == receipt["shared_colors"]
    for index, stored in enumerate(receipt["folds"]):
        train = groups[index], groups[index + 2]
        held = groups[1 - index], groups[3 - index]
        weights = [sum(len(group[key]) for key in shared) for group in train]
        amounts = [sum(len(group[key]) for key in shared) for group in held]
        np.testing.assert_array_equal(amounts, stored["test_pixels"])
        totals = [selected[i].sum() for i in (1 - index, 3 - index)]
        coverage = np.divide(amounts, totals)
        np.testing.assert_allclose(coverage, stored["coverage"])
        eligible = len(shared) >= 128 and min(coverage) >= .10
        assert eligible == stored["admitted"]
        if not shared:
            assert not stored["passed"]
            continue
        errors = np.zeros((2, 2), dtype=np.int64)
        for key in shared:
            a, b = train[0][key], train[1][key]
            codes_rgb = np.array([key >> 16, (key >> 8) & 255, key & 255])
            bounds = np.rint(codes_rgb * .2), np.rint(codes_rgb * .2 + 204)
            pooled_weights = np.repeat([weights[1], weights[0]], [len(a), len(b)])
            pooled = median_from_histogram(np.concatenate([a, b]), pooled_weights)
            local = median_from_histogram(a), median_from_histogram(b)
            for zone in range(2):
                local_value, pooled_value = [np.clip(values, *bounds).astype(np.int16)
                                             for values in (local[zone], pooled)]
                truth = held[zone][key].astype(np.int16)
                errors[:, zone] += [np.abs(truth - v).sum() for v in (pooled_value, local_value)]
        errors = errors / (3 * np.asarray(amounts))
        np.testing.assert_allclose(errors[0], stored["global_mae"])
        np.testing.assert_allclose(errors[1], stored["regional_mae"])
        improvement = errors[0] - errors[1]
        np.testing.assert_allclose(improvement.mean(), stored["equal_zone_improvement"])
        assert stored["passed"] == (eligible and improvement.mean() >= .5 and improvement.min() >= -.5)


def verify(base, first, repeat):
    files = sorted(path.name for path in first.iterdir() if path.is_file())
    assert files == sorted(path.name for path in repeat.iterdir() if path.is_file())
    assert all(digest(first / name) == digest(repeat / name) for name in files)
    report = read(first / "results.json")
    parent = base / "s24-secondary-light-style-a"
    checked = 0
    for key in SCENES:
        row = report["scenes"][key]
        inputs = row["inputs"]
        source = checked_rgb(parent / "inputs" / key / "target.png", inputs["target"])
        desired = checked_rgb(parent / f"{key}-3-expected.png", inputs["expected"])
        mask_file = base / "s24-mixed-light-index-v1" / f"{key}.png"
        assert digest(mask_file) == inputs["mask"]
        with Image.open(mask_file) as image:
            secondary = np.asarray(image.convert("L")) != 0
        regions = (~secondary, secondary)
        colors = source.astype(np.int64) @ [65536, 256, 1]
        split_colors = [colors[region] for region in regions]
        split_desired = [desired[region] for region in regions]
        for name in ("global", "regional"):
            result = checked_rgb(first / f"{key}-{name}.png", row["artifacts"][name])
            split_result = [result[region] for region in regions]
            if name == "global":
                checked += verify_map(split_colors[0], split_desired[0], split_colors[1],
                                      split_desired[1], *split_result, False)
            else:
                for color, truth, actual in zip(split_colors, split_desired, split_result, strict=True):
                    checked += verify_map(color, truth, color, truth, actual, actual, False)
            errors = [float(np.abs(actual.astype(np.int16) - truth).mean())
                      for actual, truth in zip(split_result, split_desired, strict=True)]
            scores = row["scores"][name]
            np.testing.assert_allclose(errors, [scores[label]["mae"] for label in ("primary", "secondary")])
            np.testing.assert_allclose(np.mean(errors), row[f"{name}_equal_zone_mae"])
        verify_held(source, desired, secondary, row["held"])
    print(f"{len(files)} repeat artifacts, {checked} exact color/channel checks and four held-out folds.")
    print(digest(first / "results.json"))


if __name__ == "__main__":
    parser = ArgumentParser(description=__doc__)
    for argument in ("base", "first", "repeat"):
        parser.add_argument(argument, type=Path)
    verify(**vars(parser.parse_args()))
