"""Test matched capture-light contrasts before single-reference grade selection."""

from argparse import ArgumentParser
from pathlib import Path
from time import monotonic
import json

import cv2
import numpy as np

from prepare_equalizer_matched_lighting import HOLDOUT, LIGHTS, PROTOCOL, RAW, TRAIN
from probe_darktable_info_balance import output_metrics
from probe_equalizer_crossed_capture import COHORT, regions
from probe_equalizer_hue_replay import render
from probe_equalizer_single_reference_recognition import CLASSES, decide, extract, load_test, sample, training
from probe_target_mirror_chroma import checked_rgb, digest, panel, save
from probe_warmth_development_workbench import STRENGTH
from spatial_render import finish_spatial


ARMS = ("all-features", "without-light-directions")
FROZEN_REPLAY_PATH = "equalizer-single-reference-recognition-20261205-a"


def illuminate(features):
    light_changes = np.stack([features[scene, "lamp", state] - features[scene, "ambient", state]
                              for scene in TRAIN for state in CLASSES])
    _, magnitudes, right = np.linalg.svd(light_changes, full_matrices=False)
    chosen = right[magnitudes > magnitudes[0] * 1e-10]

    def reduced(vector):
        return vector - (vector @ chosen.T) @ chosen

    np.testing.assert_allclose(reduced(light_changes), 0., atol=1e-10)
    energies = {}
    for state in ("grass", "snow"):
        edit = np.stack([features[scene, light, state] - features[scene, light, "off"]
                         for scene in TRAIN for light in LIGHTS])
        old_energy = np.square(edit).sum(axis=-1)
        new_energy = np.square(reduced(edit)).sum(axis=-1)
        energies[state] = [float(new / old) if old > 0 else None
                           for new, old in zip(new_energy, old_energy, strict=True)]
    return reduced, {"rank": len(chosen), "singular_values": magnitudes.tolist(), "edit_energy_fraction": energies}


def fit_camera_input(native):
    document = json.loads((native / "manifest.json").read_bytes())
    if document["protocol"] != digest(PROTOCOL) or tuple(document["train"]) != TRAIN or tuple(document["holdout"]) != HOLDOUT:
        raise ValueError("Mismatched prepared-scene identities")
    if set(document["raw"]) != set(RAW) or set(TRAIN).intersection(HOLDOUT):
        raise ValueError("Unexpected scene groups")
    samples = {}
    for scene in (*TRAIN, *HOLDOUT):
        for light in LIGHTS:
            for state in CLASSES:
                name = f"{scene}-{light}-{state}"
                samples[scene, light, state] = extract(checked_rgb(native / f"{name}.png", document["outputs"][name]["sha256"]))[0]
    centers = np.stack([np.mean([samples[scene, light, state] for scene in TRAIN for light in LIGHTS], axis=0)
                        for state in CLASSES])
    reduced, info = illuminate(samples)
    return samples, centers, reduced, info


def classify(feature, centers, project):
    return {name: selection
            for name, selection in (("all-features", decide(feature, centers, 256)),
                                    ("without-light-directions", decide(project(feature), project(centers), 256)))}


def run(base, native, out, reverse):
    start = monotonic()
    features, centers, project, fit = fit_camera_input(native)
    frozen = json.loads((base / FROZEN_REPLAY_PATH / "results.json").read_bytes())
    _, models, calibration = training(base)
    assert calibration == frozen["calibration"]
    test = load_test(base)
    synclight = {f"{scene}-{light}": {state: classify(features[scene, light, state], centers, project)
                                      for state in CLASSES} for scene in HOLDOUT for light in LIGHTS}
    order = tuple(reversed(COHORT)) if reverse else COHORT
    mit = {ref: {state: classify(extract(sample(test, ref, state))[0], centers, project)
                 for state in CLASSES} for ref in order}
    originals = {key: sample(test, key, "off") for key in COHORT}
    graded = {key: {state: finish_spatial(target, render(target, params), STRENGTH)
                   for state, params in models.items()} | {"off": target} for key, target in originals.items()}
    out.mkdir()
    outputs, details, boards = {}, {}, {}
    cases = [(target, ref) for target in order for ref in order if target.split("-")[0] != ref.split("-")[0]]
    for target, ref in cases:
        identifier = f"{target}-from-{ref}"
        outputs[identifier] = {}
        for arm in ARMS:
            outputs[identifier][arm] = {}
            for state in CLASSES:
                predicted_label, _ = mit[ref][state][arm]
                frame = graded[target][predicted_label]
                prior_name = f"{identifier}-known-operation-{predicted_label}.png"
                expected_render = checked_rgb(base / FROZEN_REPLAY_PATH / prior_name,
                                               frozen["outputs"][identifier]["known-operation"][predicted_label])
                np.testing.assert_array_equal(frame, expected_render)
                outputs[identifier][arm][state] = save(out / f"{identifier}-{arm}-{state}.png", frame)

    for target, ref in cases:
        identifier = f"{target}-from-{ref}"
        original = originals[target]
        actual = {state: finish_spatial(original, sample(test, target, state), STRENGTH)
                  for state in ("grass", "snow")}
        frames = {arm: {state: checked_rgb(out / f"{identifier}-{arm}-{state}.png", outputs[identifier][arm][state])
                        for state in CLASSES} for arm in ARMS}
        details[identifier] = {state: {arm: output_metrics(original, expected,
            {"off": artwork["off"], "on": artwork[state]}, regions(original, expected, {}))
            for arm, artwork in frames.items()} for state, expected in actual.items()}
        boards[identifier] = {"target": original, "all features": frames[ARMS[0]]["grass"],
                              "no light directions": frames[ARMS[1]]["grass"], "native": actual["grass"]}
        if monotonic() - start > 180:
            raise TimeoutError("Development budget exhausted")
    proof = {"native_manifest_sha256": digest(native / "manifest.json"),
             "renderer": digest(base / FROZEN_REPLAY_PATH / "results.json"), "renderer_calibration": calibration,
             "protocol": digest(PROTOCOL), "source": digest(Path(__file__)), "fit": fit,
             "synclight": synclight, "mit": mit, "details": details, "outputs": outputs,
             "board": panel(out / "compare.png", dict(sorted(boards.items())))}
    (out / "results.json").write_text(json.dumps(proof, sort_keys=True, indent=2, allow_nan=False) + "\n",
                                     encoding="utf-8")
    print(f"Analysis {monotonic() - start:.2f}s", flush=True)


if __name__ == "__main__":
    cv2.setNumThreads(1)
    parser = ArgumentParser(description=__doc__)
    parser.add_argument("base", type=Path)
    parser.add_argument("native", type=Path)
    parser.add_argument("out", type=Path)
    parser.add_argument("--reverse", action="store_true")
    run(**vars(parser.parse_args()))
