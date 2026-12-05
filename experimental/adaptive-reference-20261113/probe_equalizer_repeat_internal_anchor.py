"""Predict the ordinary repeat response from weakly affected regions of one reference."""

from argparse import ArgumentParser
import json
from pathlib import Path
from time import monotonic

import numpy as np

from prepare_equalizer_matched_lighting import LIGHTS, TRAIN
from probe_equalizer_embedded_delta import SOURCES
from probe_equalizer_repeat_response import define_threshold, evaluate
from probe_equalizer_single_reference_recognition import CLASSES
from probe_target_mirror_chroma import checked_json, checked_rgb, digest


PROTOCOL = Path(__file__).with_name("equalizer-repeat-internal-anchor-protocol.md")
REPEAT_FOLDER = "equalizer-repeat-response-20261205-a"
REPEAT_SHA = "656c55ff6f6d03bd711df8d31d74de5decfc3a4e4f2020b89f59fbfeb8747dc6"


def anchor_pixels(image, once, twice):
    values = image.astype(np.int16)
    channel_sum = values.sum(axis=2)
    weak_first = np.abs(once.astype(np.int16) - values).sum(axis=2) <= 3
    weak_second = np.abs(twice.astype(np.int16) - once.astype(np.int16)).sum(axis=2) <= 3
    selected = ((values.max(axis=2) - values.min(axis=2) <= 32) &
                (channel_sum >= 96) & (channel_sum <= 672) & weak_first & weak_second)
    return values[selected], selected.size


def chroma_lightness(image, once, twice):
    rgb, area = anchor_pixels(image, once, twice)
    count = len(rgb)
    if count < max(64, .01 * area):
        return count, area, None
    light = rgb.sum(axis=1)
    red, green, blue = rgb.T
    features = np.median(np.column_stack(((red - green) / light, (blue - green) / light, light / 765)), axis=0)
    return count, area, features.tolist()


def fit_ordinary_response(names, observations):
    anchors = [observations[f"{room}-{light}-off"] for room in names for light in LIGHTS]
    anchors = [row for row in anchors if row["features"] is not None and row["original_score"] is not None]
    if len(anchors) < 2:
        return None
    features = np.array([entry["features"] for entry in anchors])
    raw = np.array([entry["original_score"] for entry in anchors])
    center = features.mean(axis=0)
    spread = features.std(axis=0)
    spread[spread < 1e-6] = 1
    features = (features - center) / spread
    standard = features.T @ features + np.eye(3)
    coefficients = np.linalg.solve(standard, features.T @ (raw - raw.mean()))
    return {"center": center.tolist(), "spread": spread.tolist(), "weights": coefficients.tolist(),
            "intercept": float(raw.mean()), "support": len(anchors)}


def compensated_score(entry, model):
    if model is None or entry["features"] is None or entry["original_score"] is None:
        return None, None
    feature = (np.asarray(entry["features"]) - model["center"]) / model["spread"]
    ordinary = float(feature @ model["weights"] + model["intercept"])
    return ordinary, entry["original_score"] - ordinary


def check_feature_drift(observations):
    captures = sorted({name.rsplit("-", 1)[0] for name in observations})
    output = {}
    for name in captures:
        off, *edited = (observations[f"{name}-{state}"] for state in CLASSES)
        other = {}
        for label, entry in zip(CLASSES[1:], edited, strict=True):
            initial, changed = off["features"], entry["features"]
            other[label] = (np.subtract(changed, initial).tolist()
                            if initial is not None and changed is not None else None)
        output[name] = other
    return output


def run(base, out, reverse):
    start = monotonic()
    root = base / REPEAT_FOLDER
    previous = checked_json(root / "results.json", REPEAT_SHA)
    observations = {}
    for name, item in sorted(previous["observations"].items(), reverse=reverse):
        images = [checked_rgb(root / name / f"{role}.png", item["images"][role])
                  for role in ("input", "once", "twice")]
        count, area, features = chroma_lightness(*images)
        observations[name] = {"pixels": count, "area": area, "features": features, "original_score": item["score"]}
    full = fit_ordinary_response(TRAIN, observations)
    leave_room = {room: fit_ordinary_response(tuple(name for name in TRAIN if name != room), observations)
                  for room in TRAIN}
    for name, row in observations.items():
        room = name.split("-", 1)[0]
        row["predicted_ordinary"], row["score"] = compensated_score(row, leave_room.get(room, full))
    fit = define_threshold(observations)
    threshold = fit["threshold"]
    for row in observations.values():
        value = row["score"]
        row["selected"] = threshold is not None and value is not None and value < threshold

    sources = {family: (base / name, checked_json(base / name / "native-results.json", sha))
               for family, (name, sha) in SOURCES.items()}
    out.mkdir()
    cases, board = evaluate(base, out, observations, sources, reverse)
    report = {"source_report": REPEAT_SHA, "protocol": digest(PROTOCOL), "script": digest(Path(__file__)),
              "observations": observations, "fit": fit, "full": full, "leave_room": leave_room,
              "matched_anchor_drift": check_feature_drift(observations), "cases": cases, "board": board}
    (out / "results.json").write_text(json.dumps(report, sort_keys=True, indent=2, allow_nan=False) + "\n",
                                     encoding="utf-8")
    duration = monotonic() - start
    print(f"Run took {duration:.2f}s. Calibration {fit}.", flush=True)
    if duration > 180:
        raise TimeoutError("Exceeded fixed development budget")


if __name__ == "__main__":
    parser = ArgumentParser(description=__doc__)
    parser.add_argument("base", type=Path)
    parser.add_argument("out", type=Path)
    parser.add_argument("--reverse", action="store_true")
    run(**vars(parser.parse_args()))
