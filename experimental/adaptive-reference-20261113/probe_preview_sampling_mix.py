"""Test whether low-variation sampling repairs small before/after color replay."""
from argparse import ArgumentParser
import json
from hashlib import sha256
from pathlib import Path

import numpy as np

from probe_aligned_cubic_pilot import thumbnail_pair
from probe_authored_portrait_axis_limits import cohort
from probe_authored_reference_original_axes import PHASES, originals
from probe_authored_sparse_correspondence import fit
from probe_canon_authored_cross_scene import reference_pairs
from probe_colour_density_ratio import evaluate
from probe_portrait_published_edits import diagnose_alignment
from probe_signature_portrait_opposed_grades import passed_image
from probe_target_mirror_chroma import checked_json, checked_rgb, panel, save
from probe_warmth_development_workbench import STRENGTH
from spatial_render import finish_spatial

SMALL_RUN = "camera-preview-paired-edit-20261206-a"
SMALL_SHA = "45eea18195ac9a3beb716271c84f5e33849880b9b34134b380d6d8b11c497bf3"
ARMS = ("uniform", "low-variation")


def neighbourhood_change(frame):
    rgb = frame.astype(np.int32)
    h, w = rgb.shape[:2]
    padded = np.pad(rgb, ((1, 1), (1, 1), (0, 0)), mode="edge")
    variation = np.zeros((h, w), dtype=np.int32)
    for y, x in ((0, 0), (0, 1), (0, 2), (1, 0), (1, 2), (2, 0), (2, 1), (2, 2)):
        variation += np.abs(padded[y:y+h, x:x+w] - rgb).sum(axis=-1, dtype=np.int32)
    return variation.ravel()


def by_variation(before, train):
    eligible = np.flatnonzero(train)
    bins = ((before.reshape(-1, 3) // 64) @ [16, 4, 1])
    variation = neighbourhood_change(before)
    own = {name: [] for name in ARMS}
    for block in np.unique(bins[eligible]):
        pool = eligible[bins[eligible] == block]
        count = (len(pool) + 1) // 2
        uniform = pool[np.arange(count) * len(pool) // count]
        ranked = pool[np.argsort(variation[pool], kind="stable")[:count]]
        own["uniform"].append(uniform)
        own["low-variation"].append(ranked)
    points = {name: np.sort(np.concatenate(data)) for name, data in own.items()}
    count = {name: np.bincount(bins[data], minlength=64).tolist() for name, data in points.items()}
    if count["uniform"] != count["low-variation"]:
        raise ValueError("The sample arms must have matching color-bin counts")
    for array in points.values():
        if len(np.unique(array)) != len(array) or not train.ravel()[array].all():
            raise ValueError("Sampling touched duplicate or held-out points")
    return points, {name: {"mean_local_rgb8_difference": float(variation[array].mean() / 24),
                           "bins": count[name],
                           "points_sha256_le32": sha256(array.astype("<i4").tobytes()).hexdigest()}
                    for name, array in points.items()}


def predict(base, output, reverse):
    references = dict(reference_pairs(base))
    targets = originals(base)
    records = {}
    for name in sorted(targets, reverse=reverse):
        reference = references[name]
        target = targets[name]
        records[name] = {"phases": {}}
        first = reference["unchanged"]
        small, _ = thumbnail_pair(first, first)
        yy, xx = np.indices(small.shape[:2])
        train = (xx // 16 + yy // 16) % 2 == 0
        points, sample = by_variation(small, train)
        records[name]["sampling"] = sample
        for phase in PHASES[::-1] if reverse else PHASES:
            after, before = thumbnail_pair(reference[phase], first)
            np.testing.assert_array_equal(small, before)
            geometry = diagnose_alignment(before, after)
            if geometry["gradient_cosine"] < .95 or max(map(abs, geometry["shift"])) > 1:
                raise ValueError(f"The frozen reference pair no longer meets alignment: {name} {phase}")
            variants = records[name]["phases"][phase] = {}
            for arm, selected in points.items():
                frame, evidence = fit(before, after, train, selected, target)
                if phase == "unchanged":
                    np.testing.assert_array_equal(frame, target)
                variants[arm] = {"fit": evidence, "sha256": save(output / f"{name}-{phase}-{arm}.png", frame),
                                 "effective_channel_points": ((after.reshape(-1, 3)[selected] > 2) &
                                                              (after.reshape(-1, 3)[selected] < 253)).sum(axis=0).tolist()}
    return records


def evaluate_run(base, output, predictions):
    previous = base / SMALL_RUN
    archived = checked_json(previous / "evidence.json", SMALL_SHA)
    scores, frames = {}, {}
    for name, original, edited, baseline, masks, paired in cohort(base):
        truth = finish_spatial(original, edited, STRENGTH)
        arms = {"13": baseline, "full": {"unchanged": original, "authored": paired}}
        for phase in PHASES:
            arms.setdefault("old256", {})[phase] = checked_rgb(
                previous / f"{name}-{phase}-matched-preview.png",
                archived["predictions"][name][phase]["matched-preview"]["output"])
            for arm in ARMS:
                sha = predictions[name]["phases"][phase][arm]["sha256"]
                arms.setdefault(arm, {})[phase] = checked_rgb(output / f"{name}-{phase}-{arm}.png", sha)

        scores[name] = {}
        for arm, outputs in arms.items():
            regions = evaluate(name, original, truth, outputs, masks)["regions"]
            passes = {phase: passed_image(row) for phase, row in regions.items()}
            if arm in ARMS:
                for measure_phase, input_phase in (("off", "unchanged"), ("on", "authored")):
                    passes[measure_phase] &= predictions[name]["phases"][input_phase][arm]["fit"]["accepted"]
            item = scores[name][arm] = {"regions": regions, "passes": passes, "joint": all(passes.values())}
            if arm == "old256":
                prior = archived["cases"][name]["matched-preview"]
                if regions != prior["scores"] or item["joint"] != prior["passed"]["joint"]:
                    raise ValueError("The archived small-reference scoring did not reproduce")
            if arm in ARMS:
                origin = scores[name]["old256"]["regions"]
                item["worst_increase_from_old256"] = max(row["mae"] - origin[phase][zone]["mae"]
                                                       for phase, zones in regions.items()
                                                       for zone, row in zones.items())
        for phase in PHASES:
            frames[f"{name} / {phase}"] = {arm: values[phase] for arm, values in arms.items()}
            frames[f"{name} / {phase}"]["desired"] = truth if phase == "authored" else original
    results = {arm: sum(row[arm]["joint"] for row in scores.values()) for arm in arms}
    advance = (results["low-variation"] == len(scores) and results["uniform"] < len(scores) and
               all(row["low-variation"]["worst_increase_from_old256"] <= .5 for row in scores.values()))
    return {"cases": scores, "counts": results, "advance": advance,
            "board_sha256": panel(output / "compare.png", frames)}


def run(base, output, reverse):
    output.mkdir()
    predictions = predict(base, output, reverse)
    outcome = evaluate_run(base, output, predictions)
    result = {"strength": STRENGTH, "old256_sha256": SMALL_SHA, "predictions": predictions, **outcome}
    (output / "results.json").write_text(json.dumps(result, indent=2, sort_keys=True, allow_nan=False) + "\n",
                                        encoding="utf-8", newline="\n")
    print(outcome["counts"], "advance", outcome["advance"], flush=True)


if __name__ == "__main__":
    parser = ArgumentParser(description=__doc__)
    parser.add_argument("base", type=Path)
    parser.add_argument("output", type=Path)
    parser.add_argument("--reverse", action="store_true")
    args = parser.parse_args()
    run(**vars(args))
