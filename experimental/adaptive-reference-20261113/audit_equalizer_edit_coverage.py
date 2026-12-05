"""Measure whether source edit samples actually cover the target's edited colors."""

from argparse import ArgumentParser
from pathlib import Path
import json

import numpy as np
from PIL import Image
from scipy.spatial import cKDTree

from probe_equalizer_crossed_capture import COHORT, PRESETS, ROOMS
from probe_equalizer_hue_replay import checker
from probe_target_mirror_chroma import digest

MINIMUM = 64
RADIUS = 12


def read(path):
    return json.loads(path.read_bytes())


def image(path, expected):
    if digest(path) != expected:
        raise ValueError(f"Changed frozen image: {path}")
    with Image.open(path) as picture:
        if picture.mode != "RGB":
            raise ValueError(f"Expected RGB: {path}")
        return np.asarray(picture).astype(np.int16)


def source_images(root, info):
    photos = {label: image(root / f"{label}.png", row["sha256"]) for label, row in info["outputs"].items()}
    result = {}
    for name in COHORT:
        before, after = (photos[f"{name}-{phase}"] for phase in ("off", "on"))
        target_strength = (4 * after + before + 2) // 5
        signal = target_strength - before
        amount = np.abs(signal).mean(axis=-1)
        result[name] = {"original": before, "expected": target_strength, "signal": signal,
                        "active": amount >= 3, "preserve": amount <= 1}
    return result


def search_index(names, photos):
    samples = np.concatenate([photos[ref]["original"][photos[ref]["active"] & checker(photos[ref]["original"])]
                              for ref in names])
    unique = np.unique(samples, axis=0)
    return cKDTree(unique) if len(unique) else None


def coverage(tree, colours):
    if tree is None or not len(colours):
        return np.zeros(len(colours), dtype=bool)
    distances, _ = tree.query(colours.astype(np.float64), workers=1)
    return distances <= RADIUS


def measure(observed, expected):
    if len(expected) < MINIMUM:
        return {"pixels": len(expected), "rgb8_mae": None, "projection": None}
    observed, expected = observed.astype(np.int64), expected.astype(np.int64)
    average = float(np.abs(observed - expected).mean())
    angle = float((observed * expected).sum() / (expected ** 2).sum())
    return {"pixels": len(expected), "rgb8_mae": average, "projection": angle}


def audit(source, compare, reverse):
    data = read(source / "native-results.json")
    run = read(compare / "results.json")
    if digest(source / "native-results.json") != run["native_manifest_sha256"]:
        raise ValueError("Wrong native archive")
    receipts = read(compare / "exports.json")
    photos = source_images(source, data)
    trees = {name: search_index([name], photos) for name in COHORT}
    group_trees = {room: search_index([name for name in COHORT if name.startswith(room + "-")], photos)
                   for room in ROOMS}
    activity = {name: {"edited": int(row["active"].sum()), "preserved": int(row["preserve"].sum()),
                       "source_train_active": int((row["active"] & checker(row["original"])).sum())}
                for name, row in photos.items()}
    data_rows = {}
    for key in sorted(run["score"], reverse=reverse):
        target, ref = key.split("-from-")
        row = photos[target]
        support = {"single-lamp": trees[ref], "both-lamps": group_trees[ref.split("-")[0]]}
        active_colors = row["original"][row["active"]]
        expected = row["signal"][row["active"]]
        data_rows[key] = {"both_sides_active": min(activity[target]["edited"], activity[ref]["edited"]) >= MINIMUM,
                          "arms": {}}
        for arm, tree in support.items():
            mask = coverage(tree, active_colors)
            frames = {state: image(compare / f"{key}-{arm}-{state}.png", run["paired_outputs"][key][arm][state])
                      for state in ("off", "on")}
            delta = (frames["on"] - frames["off"])[row["active"]]
            original_score = run["score"][key][arm]
            data_rows[key]["arms"][arm] = {
                "covered": int(mask.sum()), "covered_fraction": float(mask.mean()) if len(mask) else None,
                "inside": measure(delta[mask], expected[mask]), "outside": measure(delta[~mask], expected[~mask]),
                "joint": original_score["joint"], "all_edited_projection": original_score["results"]["response"]["edited"].get("projection"),
                "preserved_rgb8_mae": original_score["results"]["on"]["preserved"]["mae"],
            }
        normal = run["score"][key]["13"]
        for state in ("off", "on"):
            proof = receipts["outputs"][target][f"{ref}-{state}"]
            identity = image(compare / "13" / "cases" / target / f"{ref}-{state}.png", proof["output"])
            if identity.shape != row["original"].shape:
                raise ValueError("Unexpected normal export geometry")
        data_rows[key]["ordinary"] = {
            "joint": normal["joint"], "all_edited_projection": normal["results"]["response"]["edited"].get("projection"),
            "preserved_rgb8_mae": normal["results"]["on"]["preserved"]["mae"],
        }
    return {"native_manifest_sha256": run["native_manifest_sha256"], "study_protocol": run["protocol"],
            "observed_edit_counts": activity, "source_pairs": {name: row["sha256"] for name, row in data["outputs"].items()},
            "results_sha256": digest(compare / "results.json"), "cases": data_rows}


def run(base, output, reverse, grass_native, grass_workbench, snow_native, snow_workbench):
    response = coverage(cKDTree([[0., 0., 0.]]), np.array([[12, 0, 0], [12, 1, 0]]))
    np.testing.assert_array_equal(response, [True, False])
    np.testing.assert_array_equal(coverage(None, np.ones((2, 3))), [False, False])
    studies = {
        "grass": (grass_native, grass_workbench),
        "snow": (snow_native, snow_workbench),
    }
    record = {name: audit(base / studies[name][0], base / studies[name][1], reverse)
              for name in sorted(studies, reverse=reverse)}
    if output.exists():
        raise FileExistsError(output)
    output.write_text(json.dumps({"studies": record, "grass_protocol_sha256": digest(PRESETS["grass"][1]),
                                  "distance": RADIUS}, sort_keys=True, allow_nan=False, indent=2) + "\n", encoding="utf-8")


if __name__ == "__main__":
    parser = ArgumentParser(description=__doc__)
    parser.add_argument("base", type=Path)
    parser.add_argument("output", type=Path)
    parser.add_argument("--reverse", action="store_true")
    parser.add_argument("--grass-native", default="equalizer-grass-crossed-native-20261205-a")
    parser.add_argument("--grass-workbench", default="equalizer-grass-crossed-workbench-20261205")
    parser.add_argument("--snow-native", default="equalizer-crossed-capture-native-20261205-a")
    parser.add_argument("--snow-workbench", default="equalizer-crossed-capture-workbench-20261205")
    run(**vars(parser.parse_args()))
