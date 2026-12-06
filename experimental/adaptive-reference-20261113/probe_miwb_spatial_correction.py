"""Separate spatial and global components of a fixed mixed-light correction."""

from argparse import ArgumentParser
from pathlib import Path

import numpy as np

from probe_luma_chroma_decouple import LUMA, combine_linear, linear
from probe_miwb_single_rgb_pilot import RECEIPT, REGIONS, SCENES, STATES, capture, rectangles, score, warm
from probe_target_mirror_chroma import checked_json, checked_rgb, digest, json_to, panel, save


PARENT_SHA = "c3ab51063f7a2317399728370d0b6c4c00a11b1999c8dc5556518003980f9c19"
PARENT = "miwb-preset-run-20261206-a"
ARMS = ("five-native", "single-rgb")
PROTOCOL = Path(__file__).with_name("miwb-spatial-correction-protocol.md")


def correction(original, adjusted):
    first, second = linear(original), linear(adjusted)
    valid = (((original >= 4) & (original <= 251)) & ((adjusted >= 4) & (adjusted <= 251))).all(axis=-1)
    if not valid.any():
        return original.copy(), {"coverage": 0., "compressed_fraction": 0., "luma_error_p95": 0.}
    a, b = first[valid], second[valid]
    difference = np.log(b / (b @ LUMA)[:, None]) - np.log(a / (a @ LUMA)[:, None])
    central = np.median(difference, axis=0)
    chroma = first.copy()
    chroma[valid] *= np.exp(difference - central)
    output, diagnostics = combine_linear(original, chroma)
    output[~valid] = original[~valid]
    return output, {"coverage": float(valid.mean()), "removed_log_chroma": central.tolist(), **diagnostics}


def controls():
    gray = np.full((32, 32, 3), 130, dtype=np.uint8)
    uniform = warm(gray)
    neutral, _ = correction(gray, uniform)
    np.testing.assert_array_equal(neutral, gray)
    partial = gray.copy()
    partial[:12] = uniform[:12]
    output, _ = correction(gray, partial)
    np.testing.assert_array_equal(output[12:], gray[12:])
    assert np.abs(output[:12].astype(np.int16) - gray[:12]).mean() >= 1


def change(first, second, masks, anchor, support):
    without_tone, _ = combine_linear(anchor, linear(second))
    same_tone, _ = combine_linear(anchor, linear(first))
    error = {}
    for zone, area in masks.items():
        mask = area & support
        cov = float(support[area].mean())
        record = {"coverage": cov, "rgb8_drift": None, "same_luma_drift": None}
        if cov >= .8:
            record["rgb8_drift"] = float(np.abs(first[mask].astype(np.int16) - second[mask]).mean())
            record["same_luma_drift"] = float(np.abs(without_tone[mask].astype(np.int16) - same_tone[mask]).mean())
        error[zone] = record
    return error


def run(base, out, reverse):
    controls()
    source = base / "miwb-preset-pilot-20261206"
    parent = checked_json(base / PARENT / "evidence.json", PARENT_SHA)
    receipts = checked_json(source / "receipt.json", RECEIPT)
    bounds = checked_json(Path(__file__).with_name("lsmi-daylight-switch-warmth-regions.json"), REGIONS)
    out.mkdir()
    results, boards = {}, {}
    for scene in sorted(SCENES, reverse=reverse):
        images, days, answers, scores = {}, {}, {}, {}
        for state in STATES:
            key = f"{scene}_{state}"
            album = receipts["cases"][key]
            day, neutral = (capture(source / f"{key}-{tag}.png", album[tag])[0] for tag in ("D", "GT"))
            days[state], answers[state] = day, neutral
            variant = warm(day)
            layout = bounds["scenes"][scene]
            masks = rectangles(day.shape, {name: layout[name] for name in ("wall_left", "protect")})
            masks["whole"] = np.ones_like(masks["wall_left"])
            images[state] = {"daylight": day}
            scores[state] = {}
            for arm in ARMS:
                ids = parent["cases"][scene]["frames"][state]["hashes"][arm]
                off, on = (checked_rgb(base / PARENT / f"{key}-{arm}-{tag}.png", identity)
                           for tag, identity in zip(("off", "on"), ids, strict=True))
                first, neutral_meta = correction(day, off)
                second, edited_meta = correction(variant, on)
                scores[state][arm] = {"metrics": score(first, neutral, second, day, masks),
                                      "trace": {"off": neutral_meta, "on": edited_meta},
                                      "files": {tag: save(out / f"{key}-{arm}-{tag}.png", picture)
                                                for tag, picture in (("off", first), ("on", second))}}
                images[state][arm] = off
                images[state][f"{arm}-spatial"] = first
            boards[key] = {"daylight": day, "mixed correction": images[state]["single-rgb"],
                           "spatial correction": images[state]["single-rgb-spatial"], "published target": neutral}
        supported = np.logical_and.reduce([((p >= 4) & (p <= 251)).all(axis=-1)
                                          for p in [*days.values(), *answers.values()]])
        drift = {arm: change(images["12"][arm], images["13"][arm], masks, days["12"], supported)
                 for arm in images["12"]}
        results[scene] = {"states": scores, "light_change": drift}
    json_to(out / "evidence.json", {"protocol_sha256": digest(PROTOCOL), "source_sha256": PARENT_SHA,
                                   "receipt_sha256": RECEIPT, "cases": dict(sorted(results.items())),
                                   "board_sha256": panel(out / "compare.png", dict(sorted(boards.items())))})


if __name__ == "__main__":
    parser = ArgumentParser(description=__doc__)
    parser.add_argument("base", type=Path)
    parser.add_argument("out", type=Path)
    parser.add_argument("--reverse", action="store_true")
    run(**vars(parser.parse_args()))
