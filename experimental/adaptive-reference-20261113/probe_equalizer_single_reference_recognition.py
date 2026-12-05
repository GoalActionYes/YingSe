"""Closed-set recognition of two real selective grades before RGB-only replay."""

from argparse import ArgumentParser
from pathlib import Path
from time import monotonic
import json

import cv2
import numpy as np

from probe_darktable_info_balance import output_metrics
from probe_equalizer_crossed_capture import COHORT, INPUTS, PRESETS, calibrate, regions, system
from probe_equalizer_hue_replay import SOURCE, lab, render
from probe_target_mirror_chroma import checked_json, checked_rgb, digest, panel, save
from probe_warmth_development_workbench import STRENGTH
from spatial_render import finish_spatial


PROTOCOL = Path(__file__).with_name("equalizer-single-reference-recognition-protocol.md")
CLASSES = ("off", "grass", "snow")
ROLES = {
    "first": {"off": "first-off", "grass": "first-on", "snow": "first-from-second"},
    "second": {"off": "second-off", "grass": "second-from-first", "snow": "second-on"},
    "home": {"off": "home-off", "grass": "home-from-first", "snow": "home-from-second"},
}
ARMS = {"colour": 128, "colour-neighbour": 256}


def normalized_count(keys):
    count = np.bincount(keys, minlength=128)
    return np.sqrt(count / max(1, count.sum()))


def angle_key(colours):
    angle = np.arctan2(colours[..., 1], colours[..., 0])
    return np.floor(np.mod(angle * (4 / np.pi), 8)).astype(np.intp) % 8


def transitions(first, second):
    difference = second - first
    light = difference[..., 0]
    chroma_first = first[..., 1:]
    chroma_second = second[..., 1:]
    lengths_product = np.linalg.norm(chroma_first, axis=-1) * np.linalg.norm(chroma_second, axis=-1)
    close_angle = np.sum(chroma_first * chroma_second, axis=-1) > .9238795325 * lengths_product
    valid = ((np.abs(light) >= 1) & (np.abs(light) <= 20) & close_angle &
             (np.linalg.norm(chroma_first, axis=-1) >= 8) & (np.linalg.norm(chroma_second, axis=-1) >= 8))
    anchor = (chroma_first + chroma_second)[valid]
    signed_delta = difference[..., 1:][valid] * np.sign(light[valid])[:, None]
    strength = np.linalg.norm(signed_delta, axis=-1) / np.abs(light[valid])
    ratio = np.digitize(strength, [.25, .75, 1.5])
    radial = np.sum(anchor * signed_delta, axis=-1)
    tangent = anchor[:, 0] * signed_delta[:, 1] - anchor[:, 1] * signed_delta[:, 0]
    quadrant = 2 * (radial >= 0) + (tangent >= 0)
    return (angle_key(anchor) * 4 + ratio) * 4 + quadrant


def extract(rgb):
    height, width = rgb.shape[:2]
    factor = min(1., 256 / max(width, height))
    thumb = cv2.resize(rgb, (round(width * factor), round(height * factor)), interpolation=cv2.INTER_AREA)
    colors = lab(thumb)
    chroma = colors[..., 1:]
    tone = np.digitize(colors[..., 0], [25, 50, 75])
    strength = np.digitize(np.linalg.norm(chroma, axis=-1), [8, 24, 48])
    occupancy = normalized_count(((angle_key(chroma) * 4 + tone) * 4 + strength).ravel())
    neighbour_keys = np.concatenate((transitions(colors[:, :-2], colors[:, 2:]),
                                     transitions(colors[:-2, :], colors[2:, :])))
    return np.concatenate((occupancy, normalized_count(neighbour_keys))), int(neighbour_keys.size)


def training(base):
    root = base / "darktable-info-equalizer-20261205-recovered"
    receipt = checked_json(root / "results.json", SOURCE)
    frames = {case: {label: checked_rgb(root / "native" / f"{key}.png", receipt["native"][key]["sha256"])
                     for label, key in groups.items()} for case, groups in ROLES.items()}
    originals = {case: frames[case]["off"] for case in frames}
    models, checks = {}, {}
    for label in ("grass", "snow"):
        edited = {case: values[label] for case, values in frames.items()}
        equations = {case: system(originals[case], image) for case, image in edited.items()}
        models[label], checks[label] = calibrate(tuple(frames), equations, originals, edited)
    centers = np.stack([np.mean([extract(frames[case][label])[0] for case in frames], axis=0)
                        for label in CLASSES])
    return centers, models, checks


def load_test(base):
    cohort = {}
    for label, stem in (("grass", "equalizer-grass-crossed-native-20261205-a"),
                        ("snow", "equalizer-crossed-capture-native-20261205-a")):
        folder = base / stem
        record = json.loads((folder / "native-results.json").read_bytes())
        assert record["sources"] == INPUTS and record["protocol"] == digest(PRESETS[label][1])
        cohort[label] = (folder, record)
    for key in COHORT:
        assert cohort["grass"][1]["outputs"][f"{key}-off"]["sha256"] == cohort["snow"][1]["outputs"][f"{key}-off"]["sha256"]
    return cohort


def sample(cohort, key, label):
    folder, receipt = cohort["grass" if label == "off" else label]
    role = f"{key}-{'off' if label == 'off' else 'on'}"
    entry = receipt["outputs"][role]
    return checked_rgb(folder / f"{role}.png", entry["sha256"])


def decide(features, centers, width):
    values = np.square(centers[:, :width] - features[:width]).sum(axis=1)
    return CLASSES[int(np.argmin(values))], dict(zip(CLASSES, values.tolist(), strict=True))


def run(base, out, reverse):
    started = monotonic()
    centers, models, fitted = training(base)
    cohort = load_test(base)
    order = tuple(reversed(COHORT)) if reverse else COHORT
    out.mkdir()
    predictions, scores, hashes, boards = {}, {}, {}, {}
    for name in order:
        predictions[name] = {}
        for label in CLASSES:
            feature, neighbours = extract(sample(cohort, name, label))
            predictions[name][label] = {"neighbours": neighbours}
            for arm, width in ARMS.items():
                selection, distances = decide(feature, centers, width)
                predictions[name][label][arm] = {"selection": selection, "distances": distances}

    originals = {key: sample(cohort, key, "off") for key in COHORT}
    graded = {key: {label: finish_spatial(target, render(target, coefficients), STRENGTH)
                    for label, coefficients in models.items()} | {"off": target}
              for key, target in originals.items()}
    arms = (*ARMS, "known-operation")
    for key in order:
        for ref in order:
            if key.split("-")[0] == ref.split("-")[0]:
                continue
            tag = f"{key}-from-{ref}"
            hashes[tag] = {}
            for arm in arms:
                hashes[tag][arm] = {}
                for label in CLASSES:
                    rendered_label = label if arm == "known-operation" else predictions[ref][label][arm]["selection"]
                    hashes[tag][arm][label] = save(out / f"{tag}-{arm}-{label}.png", graded[key][rendered_label])

    for key in order:
        original = originals[key]
        target_grades = {label: finish_spatial(original, sample(cohort, key, label), STRENGTH)
                         for label in ("grass", "snow")}
        for ref in order:
            if key.split("-")[0] == ref.split("-")[0]:
                continue
            tag = f"{key}-from-{ref}"
            frames = {arm: {label: checked_rgb(out / f"{tag}-{arm}-{label}.png", hashes[tag][arm][label])
                            for label in CLASSES} for arm in arms}
            scores[tag] = {}
            for label, expected in target_grades.items():
                areas = regions(original, expected, {})
                scores[tag][label] = {arm: output_metrics(original, expected,
                       {"off": pictures["off"], "on": pictures[label]}, areas) for arm, pictures in frames.items()}
            boards[tag] = {arm: frames[arm]["grass"] for arm in arms} | {"native": target_grades["grass"]}
        print(key, "scored", flush=True)
        if monotonic() - started > 180:
            raise TimeoutError("Development budget exhausted")
    report = {"reference_predictions": predictions, "score": scores, "outputs": hashes,
              "calibration": fitted, "training": SOURCE, "protocol": digest(PROTOCOL),
              "probe": digest(Path(__file__)), "board": panel(out / "compare.png", dict(sorted(boards.items())))}
    (out / "results.json").write_text(json.dumps(report, sort_keys=True, indent=2, allow_nan=False) + "\n", encoding="utf-8")
    print(f"Trial {monotonic() - started:.2f}s", flush=True)


if __name__ == "__main__":
    cv2.setNumThreads(1)
    parser = ArgumentParser(description=__doc__)
    parser.add_argument("base", type=Path)
    parser.add_argument("out", type=Path)
    parser.add_argument("--reverse", action="store_true")
    run(**vars(parser.parse_args()))
