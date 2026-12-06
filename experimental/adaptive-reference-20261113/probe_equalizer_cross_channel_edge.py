"""Screen signed cross-channel edge correlations on held-out real grades."""

from argparse import ArgumentParser
from io import BytesIO
from pathlib import Path
from time import monotonic

import cv2
import numpy as np
from PIL import Image

from prepare_equalizer_matched_lighting import HOLDOUT, LIGHTS, TRAIN
from probe_darktable_info_balance import output_metrics
from probe_equalizer_crossed_capture import COHORT, regions
from probe_equalizer_hue_replay import render
from probe_equalizer_single_reference_recognition import CLASSES, load_test, sample, training
from probe_target_mirror_chroma import checked_json, checked_rgb, digest, json_to, panel, save
from probe_warmth_development_workbench import STRENGTH
from spatial_render import finish_spatial


NATIVE = "equalizer-matched-light-native-20261205-a"
NATIVE_SHA = "547bdb2ca0cc6c70a82ed5032dfc207574a349db0115dc875a0f3226095520e0"
REPLAY = "equalizer-single-reference-recognition-20261205-a"
REPLAY_SHA = "51563ce47efcd70aa0da8139974f05dd9ab135eaf619fba585fc33eb398449e7"
PROTOCOL = Path(__file__).with_name("equalizer-cross-channel-edge-protocol.md")
ENCODINGS = ("png", "jpeg95")
METHODS = ("same-position", "signed-offset")
LUMA = np.array((.2126, .7152, .0722))


def encode_jpeg(rgb):
    stream = BytesIO()
    Image.fromarray(rgb).save(stream, format="JPEG", quality=95, subsampling=2)
    stream.seek(0)
    with Image.open(stream) as image:
        return np.array(image.convert("RGB"))


def correlation(first, second):
    norm = np.sqrt((first @ first) * (second @ second))
    return float(first @ second / norm) if norm > 0 else 0.


def half_axis_features(rgb, axis):
    line = np.moveaxis(rgb, axis, 1)
    grad = line[:, 2:] - line[:, :-2]
    center = line[:, 3:-3]
    base = grad[:, 2:-2]
    valid = (np.abs(base @ LUMA) >= 8) & np.all((center >= 8) & (center <= 247), axis=-1)
    count = int(valid.sum())
    if count < 128:
        return [0., 0.], [0.] * 4, count
    green = base[:, :, 1][valid]
    aligned = [correlation(green, base[:, :, c][valid]) for c in (0, 2)]
    lag = []
    for channel in (0, 2):
        for offset in (1, 2):
            end = grad.shape[1] - 2
            lag.append(correlation(green, grad[:, 2 + offset:end + offset, channel][valid])
                       - correlation(green, grad[:, 2 - offset:end - offset, channel][valid]))
    return aligned, lag, count


def extract(rgb):
    height, width = rgb.shape[:2]
    if max(height, width) > 768:
        scale = 768 / max(height, width)
        rgb = cv2.resize(rgb, (round(width * scale), round(height * scale)), interpolation=cv2.INTER_AREA)
    rgb = rgb.astype(np.float64)
    halves = [(half, axis) for axis in (0, 1) for half in np.array_split(rgb, 2, axis=axis)]
    rows = [half_axis_features(half, axis) for half, axis in halves]
    same = np.array([x for row in rows for x in row[0]])
    lag = np.array([x for row in rows for x in row[1]])
    return {"same-position": same, "signed-offset": np.concatenate((same, lag))}, [row[2] for row in rows]


def controls():
    rng = np.random.default_rng(2501)
    gray = rng.integers(35, 210, (96, 96), dtype=np.uint8)
    original = np.repeat(gray[..., None], 3, axis=-1)
    shifted = original.copy()
    shifted[..., 0] = np.roll(gray, 1, axis=1)
    same, lag, n = half_axis_features(original.astype(np.float64), 1)
    wrong, signal, m = half_axis_features(shifted.astype(np.float64), 1)
    if min(n, m) < 128 or not np.allclose(same, [1., 1.]):
        raise ValueError("Synthetic aligned edge control failed")
    if signal[0] - lag[0] <= .5 or wrong[0] >= same[0]:
        raise ValueError("Synthetic positive red displacement was not detected")
    return {"aligned": same, "aligned_lags": lag, "shifted_aligned": wrong, "shifted_lags": signal}


def fit(rows, labels, method):
    data = np.stack([row[method] for row in rows])
    center = data.mean(axis=0)
    scale = np.maximum(data.std(axis=0), .02)
    x = np.column_stack(((data - center) / scale, np.ones(len(data))))
    target = np.eye(len(CLASSES))[labels]
    penalty = np.diag([1.] * data.shape[1] + [0.])
    coef = np.linalg.solve(x.T @ x + penalty, x.T @ target)
    return center, scale, coef


def lookup(rgb, models):
    values, support = extract(rgb)
    choices = {}
    for name, (center, scale, coef) in models.items():
        features = values[name]
        score = np.append((features - center) / scale, 1.) @ coef
        choices[name] = {"class": CLASSES[int(np.argmax(score))], "scores": score.tolist(),
                         "features": features.tolist(), "support": support}
    return choices


def selected_grade(target, reference, label, grade):
    return target if np.array_equal(target, reference) else grade[label]


def run(base, out, reverse):
    start = monotonic()
    cv2.setNumThreads(1)
    test_control = controls()
    archive = base / NATIVE
    native = checked_json(archive / "manifest.json", NATIVE_SHA)
    frozen_dir = base / REPLAY
    frozen = checked_json(frozen_dir / "results.json", REPLAY_SHA)
    train_rows, train_classes = [], []
    order = tuple(reversed(COHORT)) if reverse else COHORT

    def sync(scene, light, state):
        key = f"{scene}-{light}-{state}"
        return checked_rgb(archive / f"{key}.png", native["outputs"][key]["sha256"])

    for scene in TRAIN:
        for light in LIGHTS:
            for label in CLASSES:
                train_rows.append(extract(sync(scene, light, label))[0])
                train_classes.append(CLASSES.index(label))
    models = {method: fit(train_rows, train_classes, method) for method in METHODS}
    test = load_test(base)
    out.mkdir()
    originals = {target: sample(test, target, "off") for target in COHORT}
    mit = {}
    references = {}
    synclight = {}
    for mode in ENCODINGS:
        convert = encode_jpeg if mode == "jpeg95" else np.asarray
        references[mode] = {ref: {label: convert(sample(test, ref, label))
                                 for label in CLASSES} for ref in order}
        mit[mode] = {ref: {label: lookup(frame, models) for label, frame in states.items()}
                     for ref, states in references[mode].items()}
        synclight[mode] = {f"{scene}-{light}": {label: lookup(convert(sync(scene, light, label)), models)
                            for label in CLASSES} for scene in HOLDOUT for light in LIGHTS}
    json_to(out / "predictions.json", {"mit": dict((mode, dict(sorted(rows.items()))) for mode, rows in mit.items()),
                                      "synclight": synclight})

    _, grade_models, calibration = training(base)
    if calibration != frozen["calibration"]:
        raise ValueError("Archived replay calibration changed")
    grades = {target: {state: finish_spatial(rgb, render(rgb, params), STRENGTH)
                       for state, params in grade_models.items()} | {"off": rgb}
              for target, rgb in originals.items()}
    for target in order:
        original = originals[target]
        np.testing.assert_array_equal(selected_grade(original, original, "grass", grades[target]), original)
    artifacts = {}
    for target in order:
        for ref in order:
            if target.split("-")[0] == ref.split("-")[0]:
                continue
            tag = f"{target}-from-{ref}"
            for label, pixels in grades[target].items():
                old_name = f"{tag}-known-operation-{label}.png"
                old = checked_rgb(frozen_dir / old_name, frozen["outputs"][tag]["known-operation"][label])
                np.testing.assert_array_equal(pixels, old)
            for mode in ENCODINGS:
                for arm in METHODS:
                    for state in CLASSES:
                        predicted = mit[mode][ref][state][arm]["class"]
                        name = f"{tag}-{mode}-{arm}-{state}"
                        frame = selected_grade(originals[target], references[mode][ref][state], predicted, grades[target])
                        artifacts[name] = save(out / f"{name}.png", frame)

    scores, board = {}, {}
    for target in COHORT:
        rgb = originals[target]
        want = {state: finish_spatial(rgb, sample(test, target, state), STRENGTH) for state in ("grass", "snow")}
        for ref in COHORT:
            if target.split("-")[0] == ref.split("-")[0]:
                continue
            tag = f"{target}-from-{ref}"
            scores[tag] = {}
            for mode in ENCODINGS:
                arms = {}
                for arm in METHODS:
                    pictures = {}
                    for state in CLASSES:
                        name = f"{tag}-{mode}-{arm}-{state}"
                        pictures[state] = checked_rgb(out / f"{name}.png", artifacts[name])
                    arms[arm] = {label: output_metrics(rgb, expected, {"off": pictures["off"], "on": pictures[label]},
                                                        regions(rgb, expected, {})) for label, expected in want.items()}
                    if mode == "png":
                        board.setdefault(tag, {"target": rgb})[arm] = pictures["grass"]
                scores[tag][mode] = arms
            board[tag]["native"] = want["grass"]
    json_to(out / "evidence.json", {"cases": scores, "control": test_control,
                                  "source": digest(Path(__file__)), "protocol": digest(PROTOCOL),
                                  "predictions": digest(out / "predictions.json"),
                                  "outputs": dict(sorted(artifacts.items())),
                                  "board": panel(out / "compare.png", board)})
    elapsed = monotonic() - start
    if elapsed > 180:
        raise TimeoutError("Development budget exceeded")
    print(f"{len(artifacts)} outputs completed in {elapsed:.2f}s", flush=True)


if __name__ == "__main__":
    arg = ArgumentParser(description=__doc__)
    arg.add_argument("base", type=Path)
    arg.add_argument("out", type=Path)
    arg.add_argument("--reverse", action="store_true")
    run(**vars(arg.parse_args()))
