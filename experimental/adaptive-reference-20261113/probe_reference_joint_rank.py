"""Test the joint ordinal distribution of RGB as a single-reference warmth cue."""

from argparse import ArgumentParser
from hashlib import sha256
import json
from pathlib import Path

import numpy as np
from PIL import Image


GROUPS = ("mit", "gros")
ENCODINGS = ("png", "jpeg")
ROLES = ("base-off", "base-on", "captured-off", "captured-on")
BINS = 4
PAIRS = ((0, 1), (0, 2), (1, 2))
ARCHIVE_SHA = "023beb1e8273565b1c6e26808badcbb40abdde93358a6de78a40593114bce252"
REPID_SHA = "aabfdaa2da58d78c1d8c3d748c08d9118b372873480f4dd619863ae8cfb3eea9"
HISTORICAL_SHA = "7b6b435036768ff4213faebae7df75e5ff29089ede299c1f254800773b869a72"


def digest(path):
    return sha256(path.read_bytes()).hexdigest()


def read_json(path, expected):
    if digest(path) != expected:
        raise ValueError(f"Unexpected archived report: {path}")
    return json.loads(path.read_bytes())


def descriptor(rgb):
    if rgb.ndim != 3 or rgb.shape[-1] != 3 or rgb.size == 0 or not np.isfinite(rgb).all():
        raise ValueError("Expected a finite RGB image")
    columns = rgb.reshape(-1, 3).T
    bins = []
    for channel in columns:
        _, inverse, counts = np.unique(channel, return_inverse=True, return_counts=True)
        rank = (np.cumsum(counts) - .5 * counts) / channel.size
        bins.append(np.floor(rank[inverse] * BINS).astype(np.intp))
    table = [np.bincount(bins[a] * BINS + bins[b], minlength=BINS**2) / columns.shape[1]
             for a, b in PAIRS]
    return np.concatenate(table)


def check_controls():
    rng = np.random.default_rng(10491)
    original = rng.uniform(.05, .95, size=(128, 128, 3))
    independent = original ** np.array([.72, 1.20, 1.7])
    coupled = original.copy()
    coupled[..., 0] = .45 * original[..., 0] + .55 * original[..., 1]
    identity, changed = descriptor(original), descriptor(coupled)
    if np.array_equal(identity, changed):
        raise ValueError("Descriptor did not respond to channel coupling")
    np.testing.assert_array_equal(identity, descriptor(independent))
    return {"independent_max_delta": float(abs(identity - descriptor(independent)).max()),
            "coupled_l2": float(np.linalg.norm(identity - changed))}


def features(path, expected):
    if digest(path) != expected:
        raise ValueError(f"Frozen reference changed: {path}")
    with Image.open(path) as image:
        if image.mode != "RGB" or image.format not in ("PNG", "JPEG"):
            raise ValueError(f"Expected an archived RGB image: {path}")
        return descriptor(np.asarray(image))


def centres(references):
    return {mode: np.stack([data for role, data in references.items() if role.endswith("-" + mode)]).mean(axis=0)
            for mode in ("off", "on")}


def predict(feature, trained):
    distances = {name: float(np.linalg.norm(feature - centre)) for name, centre in trained.items()}
    return {"decision": "on" if distances["on"] < distances["off"] else "off",
            "on_score": distances["off"] - distances["on"], "distances": distances}


def separations(fixture):
    def distance(a, b):
        return float(np.linalg.norm(fixture[a] - fixture[b]))
    aligned = {state: distance(state + "-off", state + "-on") for state in ("base", "captured")}
    lamp = {state: distance("base-" + state, "captured-" + state) for state in ("off", "on")}
    return {"edit": aligned, "lamp": lamp, "edit_min_above_lamp_max": min(aligned.values()) > max(lamp.values())}


def run(base, out):
    synthetic = check_controls()
    archive = base / "shared-warm-look-shading-bend-a"
    manifest = read_json(archive / "inputs.json", ARCHIVE_SHA)
    existing = read_json(base / "centered-chroma-quantiles-a" / "results.json", HISTORICAL_SHA)
    observations = {}
    for group in GROUPS:
        for kind in ENCODINGS:
            observations[group, kind] = {
                role: features(archive / "inputs" / group / kind / f"{role}.{kind}",
                               manifest[group][kind][role]["input"])
                for role in ROLES
            }
    trained = {group: centres(observations[group, "png"]) for group in GROUPS}
    cases = {}
    for (group, encoding), fixture in observations.items():
        training_source = next(source for source in GROUPS if source != group)
        decisions = {role: predict(data, trained[training_source]) for role, data in fixture.items()}
        cases[f"{group}/{encoding}"] = {"centres_from": training_source, "predictions": decisions,
                                       "features": {key: value.tolist() for key, value in fixture.items()},
                                       "separations": separations(fixture)}
    correct = sum(stats["decision"] == role.rsplit("-", 1)[-1]
                  for row in cases.values() for role, stats in row["predictions"].items())
    out.mkdir()
    predictions = out / "single-reference.json"
    predictions.write_text(json.dumps(cases, indent=2, allow_nan=False) + "\n", encoding="utf-8")

    replay = base / "repid-held-targets-a"
    frozen = read_json(replay / "results.json", REPID_SHA)
    real_edits = {}
    for name in ("0804", "1831", "4383", "4639"):
        pair = {role: features(replay / "inputs" / f"{name}-{role}.png",
                               frozen["inputs"][f"{name}-{role}"]["png"])
                for role in ("original", "plus25")}
        direction = {fit: predict(pair["plus25"], train)["on_score"] - predict(pair["original"], train)["on_score"]
                     for fit, train in trained.items()}
        real_edits[name] = {"joint_l2": float(np.linalg.norm(pair["original"] - pair["plus25"])),
                            "style_scores_change": direction}

    result = {"synthetic": synthetic, "correct": correct, "old_correct": existing["correct"], "total": 16,
              "by_label": {label: sum(row["predictions"][role]["decision"] == label
                                      for row in cases.values() for role in ROLES if role.endswith("-" + label))
                           for label in ("off", "on")},
              "real_edits": real_edits, "admitted_to_render": correct == 16,
              "reference_archive": ARCHIVE_SHA, "published_edits": REPID_SHA,
              "predictions": digest(predictions)}
    (out / "results.json").write_text(json.dumps(result, indent=2, allow_nan=False) + "\n", encoding="utf-8")
    print(json.dumps(result, indent=2))


if __name__ == "__main__":
    parser = ArgumentParser(description=__doc__)
    parser.add_argument("archive", type=Path)
    parser.add_argument("output", type=Path)
    args = parser.parse_args()
    run(args.archive, args.output)
