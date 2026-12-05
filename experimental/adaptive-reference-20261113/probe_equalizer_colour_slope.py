"""Render two-image chroma changes inferred from nearby lightness differences."""

from argparse import ArgumentParser
from pathlib import Path
from time import monotonic
import json

import cv2
import numpy as np

from probe_darktable_info_balance import output_metrics
from probe_equalizer_hue_replay import SOURCE, lab, regions_for
from probe_target_mirror_chroma import checked_json, checked_rgb, digest, panel, save
from probe_warmth_development_workbench import STRENGTH
from spatial_render import finish_spatial


PROTOCOL = Path(__file__).with_name("equalizer-colour-slope-protocol.md")
HUE_COUNT = 8
NEIGHBOUR_ANGLE = np.cos(np.pi / 8)
MIN_SAMPLES = 64


def hue_coordinate(chroma):
    return np.mod(np.arctan2(chroma[..., 1], chroma[..., 0]) * HUE_COUNT / (2 * np.pi), HUE_COUNT)


def edge_samples(first, second):
    displacement = second - first
    chroma_first, chroma_second = first[..., 1:], second[..., 1:]
    first_length = np.linalg.norm(chroma_first, axis=-1)
    second_length = np.linalg.norm(chroma_second, axis=-1)
    light_change = np.abs(displacement[..., 0])
    same_hue = np.sum(chroma_first * chroma_second, axis=-1) >= NEIGHBOUR_ANGLE * first_length * second_length
    selected = (first_length >= 8) & (second_length >= 8) & same_hue & (light_change >= 2) & (light_change <= 20)
    average_chroma = (chroma_first + chroma_second)[selected]
    hue = np.rint(hue_coordinate(average_chroma)).astype(np.intp) % HUE_COUNT
    slopes = displacement[..., 1:][selected] / displacement[..., 0][selected, None]
    return hue, np.clip(slopes, -.5, .5)


def describe(image):
    sampled = image[::4, ::4]
    horizontal = edge_samples(sampled[:, :-1], sampled[:, 1:])
    vertical = edge_samples(sampled[:-1, :], sampled[1:, :])
    labels = np.concatenate((horizontal[0], vertical[0]))
    slopes = np.concatenate((horizontal[1], vertical[1]))
    counts = np.bincount(labels, minlength=HUE_COUNT)
    per_hue = np.zeros((HUE_COUNT, 2), dtype=np.float32)
    center = np.zeros(HUE_COUNT, dtype=np.float32)
    bins = np.rint(hue_coordinate(sampled[..., 1:])).astype(np.intp) % HUE_COUNT
    has_colour = np.linalg.norm(sampled[..., 1:], axis=-1) >= 8
    for key in np.flatnonzero(counts >= MIN_SAMPLES):
        per_hue[key] = np.median(slopes[labels == key], axis=0)
        center[key] = np.median(sampled[..., 0][(bins == key) & has_colour])
    shared = np.median(slopes, axis=0) if len(slopes) else np.zeros(2, dtype=np.float32)
    return counts, per_hue, shared, center


def adjust(colors, source_profile, reference_profile, per_hue):
    counts, local, shared, centers = source_profile
    reference_counts, reference_local, reference_shared, _ = reference_profile
    active = (counts >= MIN_SAMPLES) & (reference_counts >= MIN_SAMPLES)
    slope = reference_local - local if per_hue else np.broadcast_to(reference_shared - shared, local.shape)
    usable = slope * active[:, None]

    angles = hue_coordinate(colors[..., 1:])
    left = np.floor(angles).astype(np.intp) % HUE_COUNT
    right = (left + 1) % HUE_COUNT
    portion = (angles - np.floor(angles))[..., None]
    light = colors[..., 0]
    delta_left = usable[left] * (light - centers[left])[..., None]
    delta_right = usable[right] * (light - centers[right])[..., None]
    fraction = np.clip((np.linalg.norm(colors[..., 1:], axis=-1) - 4.) / 4., 0., 1.)
    delta = fraction[..., None] * np.clip(delta_left * (1 - portion) + delta_right * portion, -12., 12.)
    return delta, active


def predict(target, reference, target_lab, target_profile, reference_profile, per_hue):
    if np.array_equal(target, reference):
        return target.copy(), []
    delta, usable = adjust(target_lab, target_profile, reference_profile, per_hue)
    recolored = target_lab.copy()
    recolored[..., 1:] += delta
    converted = cv2.cvtColor(recolored, cv2.COLOR_Lab2RGB)
    encoded = np.rint(np.clip(converted, 0., 1.) * 255).astype(np.uint8)
    corrected = np.where(np.any(delta != 0., axis=-1)[..., None], encoded, target)
    return finish_spatial(target, corrected, STRENGTH), np.flatnonzero(usable).tolist()


def controls():
    light = np.linspace(25, 75, 96, dtype=np.float32)
    raw = np.zeros((96, 96, 3), dtype=np.float32)
    raw[..., 0] = light
    raw[:48, :, 1] = 24 + (light - 50) * .12
    raw[48:, :, 2] = 24 - (light - 50) * .15
    edited = raw.copy()
    edited[:48, :, 1] += (light - 50) * .22
    edited[48:, :, 2] -= (light - 50) * .2
    source, changed = describe(raw), describe(edited)
    assert source[0][0] >= MIN_SAMPLES and source[0][2] >= MIN_SAMPLES
    inferred, used = adjust(raw, source, changed, True)
    assert used[0] and used[2] and inferred[24, -1, 0] > 3 and inferred[72, -1, 1] < -3
    np.testing.assert_array_equal(adjust(raw, source, source, True)[0], 0)
    neutral = np.array([[[60, 0, 0]]], dtype=np.float32)
    np.testing.assert_array_equal(adjust(neutral, source, changed, True)[0], 0)


def run(source, out, reverse):
    started = monotonic()
    known = checked_json(source / "results.json", SOURCE)
    controls()
    out.mkdir()
    states = {"first-off", "first-on", "home-off", "second-off", "second-on"}
    frames = {name: checked_rgb(source / "native" / f"{name}.png", known["native"][name]["sha256"])
              for name in sorted(states)}
    labs = {name: lab(pixels) for name, pixels in frames.items()}
    profiles = {name: describe(colors) for name, colors in labs.items()}
    keys = sorted(known["scores"], reverse=reverse)
    pairs, records, boards, identities = {}, {}, {}, {}
    for target_name in ("first", "home", "second"):
        name = f"{target_name}-off"
        image = frames[name]
        result, _ = predict(image, image, labs[name], profiles[name], profiles[name], True)
        np.testing.assert_array_equal(result, image)
        identities[target_name] = save(out / f"{target_name}-same.png", result)
    for case in keys:
        target, reference = case.split("-from-")
        target = f"{target}-off"
        records[case] = {"files": {}, "active_hues": {}}
        pairs[case] = {}
        for arm, per_hue in (("shared", False), ("by-hue", True)):
            pairs[case][arm] = {}
            records[case]["files"][arm] = {}
            records[case]["active_hues"][arm] = {}
            for state in ("off", "on"):
                name = f"{reference}-{state}"
                image, support = predict(frames[target], frames[name], labs[target], profiles[target], profiles[name], per_hue)
                pairs[case][arm][state] = image
                records[case]["files"][arm][state] = save(out / f"{case}-{arm}-{state}.png", image)
                records[case]["active_hues"][arm][state] = support

    for case in keys:
        target = case.split("-from-")[0]
        original = frames[f"{target}-off"]
        reference_scores = known["scores"][case]
        expected = checked_rgb(source / "comparisons" / case / "expected.png", reference_scores["expected"])
        areas = regions_for(target, original, expected)
        scores = {arm: output_metrics(original, expected, results, areas) for arm, results in pairs[case].items()}
        grade = source / "13" / "cases" / case / "on.png"
        normal = checked_rgb(grade, digest(grade))
        boards[case] = {"original": original, "13": normal, "shared": pairs[case]["shared"]["on"],
                        "by hue": pairs[case]["by-hue"]["on"], "native": expected}
        records[case]["scores"] = scores
        print(case, {name: (row["joint"], records[case]["active_hues"][name]) for name, row in scores.items()}, flush=True)
        if monotonic() - started > 120:
            raise TimeoutError("Development budget exhausted")
    report = {"cases": records, "same_image": identities, "board": panel(out / "compare.png", dict(sorted(boards.items()))),
              "sample_counts": {name: item[0].tolist() for name, item in profiles.items()},
              "source_sha256": SOURCE, "protocol_sha256": digest(PROTOCOL), "probe_sha256": digest(Path(__file__)),
              "synthetic_controls": True}
    (out / "results.json").write_text(json.dumps(report, sort_keys=True, indent=2, allow_nan=False) + "\n",
                                     encoding="utf-8")
    print(f"Trial {monotonic() - started:.2f}s", flush=True)


if __name__ == "__main__":
    cv2.setNumThreads(1)
    parser = ArgumentParser(description=__doc__)
    parser.add_argument("source", type=Path)
    parser.add_argument("out", type=Path)
    parser.add_argument("--reverse", action="store_true")
    run(**vars(parser.parse_args()))
