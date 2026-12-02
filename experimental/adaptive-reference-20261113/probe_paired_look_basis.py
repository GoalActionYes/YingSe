"""Fit a convex combination of registered operations using the reference pair only."""
from argparse import ArgumentParser
from pathlib import Path
from time import monotonic

import cv2
import numpy as np
from scipy.optimize import minimize
import torch

from probe_certified_library_look import (
    PREVIOUS, checked_receipts, inputs, jpeg_roundtrip, reference_codec,
)
from probe_commons_authored_portrait_replay import measure
from probe_lutbench_shared_look_coverage import DONORS, LOOKS, measure as measure_lutbench
from probe_openstill_look_intake import interpolate, read_tables
from probe_reference_original_library import SOURCES, check_structure, qualify_positive, repid_frame
from probe_repid_shared_temperature_replay import PAIRS
from probe_target_mirror_chroma import checked_json, checked_rgb, digest, json_to, panel, save
from probe_warmth_development_workbench import STRENGTH
from spatial_render import finish_spatial


CERTIFIED = "075f206b4362f7a2036e83ddbeef8a9bcd1b1381ab632f488480e9b7678112e0"
LUTBENCH = "56930bbd6064629ec9b0a68a9e4e8c4c04c3d0fc5c187ec7e183361716af7968"
LUT_RECEIPT = "4ffa6fd861e67a439e8f6fff0df7c994c88340c194c9112945765ac883262604"
POINTS = 4096
RIDGE = .004
SOLVER_SCALE = 255. ** 2
BUDGET = 240


def table_identity(side):
    axis = np.linspace(0, 1, side)
    blue, green, red = np.meshgrid(axis, axis, axis, indexing="ij")
    return np.stack((red, green, blue), axis=-1)


class FitBasis:
    def __init__(self, tables):
        chosen = sorted(name for name in tables if name != "neutral"
                        and not np.array_equal(tables[name], tables["golden-hour"]))
        self.names = chosen
        self.identity = table_identity(tables[chosen[0]].shape[0])
        self.deltas = np.stack([tables[name] - self.identity for name in chosen])
        self.features = {}

    def source_features(self, source):
        key = source.shape, source.tobytes()
        if key not in self.features:
            yy, xx = np.indices(source.shape[:2])
            block = (xx // 16 + yy // 16) % 2 == 0
            locations = []
            for mask in (block, ~block):
                indices = np.flatnonzero(mask)
                locations.append(indices[np.linspace(0, len(indices)-1, min(POINTS, len(indices)), dtype=int)])
            rgb = [source.reshape(-1, 3)[sample] / 255. for sample in locations]
            training, holdout = (
                np.stack([interpolate(delta, samples).reshape(-1) * 255 for delta in self.deltas], axis=1)
                for samples in rgb
            )
            self.features[key] = locations, rgb, training, holdout
        return self.features[key]

    def fit(self, source, reference):
        (train_pos, holdout_pos), (rgb_train, rgb_holdout), training, holdout = self.source_features(source)
        after = reference.reshape(-1, 3).astype(np.float64)
        desired = (after[train_pos] - 255 * rgb_train).reshape(-1)
        n = len(desired)
        gram = training.T @ training / n
        vector = training.T @ desired / n
        size = len(self.names)

        def objective(weights):
            return float(weights @ gram @ weights - 2 * vector @ weights + RIDGE * (weights @ weights)) / SOLVER_SCALE

        def gradient(weights):
            return 2 * (gram @ weights - vector + RIDGE * weights) / SOLVER_SCALE

        result = minimize(objective, np.zeros(size), jac=gradient, method="SLSQP",
                          bounds=[(0., 1.)] * size,
                          constraints={"type": "ineq", "fun": lambda w: 1 - w.sum(),
                                       "jac": lambda w: -np.ones_like(w)},
                          options={"maxiter": 750, "ftol": 1e-10})
        if not result.success or not np.isfinite(result.x).all():
            return None, {"route": "solver_rejected", "status": int(result.status)}
        weights = np.maximum(0, result.x)
        if weights.sum() > 1.000001:
            return None, {"route": "solver_rejected", "reason": "weight_sum"}
        if weights.sum() > 1:
            weights = weights / weights.sum()
        expected = after[holdout_pos]
        estimate = (holdout @ weights).reshape(-1, 3) + rgb_holdout * 255.
        error = np.abs(np.rint(estimate).clip(0, 255) - expected)
        reduced = gradient(weights) * SOLVER_SCALE
        gap = max(0., float(reduced @ weights) - min(0., float(reduced.min())))
        detail = {"holdout_mae": float(error.mean()), "holdout_pixels": len(expected),
                  "training_optimality_gap_rgb8_sq": gap,
                  "weight_sum": float(weights.sum()),
                  "weights": {name: float(weight) for name, weight in zip(self.names, weights, strict=True)
                              if weight > 1e-7}}
        if detail["holdout_mae"] > 3:
            return None, {"route": "reference_fit_rejected", **detail}
        color_table = self.identity + np.einsum("k,k...->...", weights, self.deltas, optimize=True)
        return color_table, {"route": "basis_replay", **detail}


def render(target, table):
    result = np.empty_like(target)
    for start in range(0, len(target), 192):
        rows = slice(start, start + 192)
        result[rows] = np.rint(interpolate(table, target[rows] / 255.) * 255).clip(0, 255).astype(np.uint8)
    return finish_spatial(target, result, STRENGTH)


def grade(target, reference, library, path, basis, fallback):
    if np.array_equal(target, reference):
        return target, {"route": "same_image", "matches": []}
    matches = sorted(name for name, source in library.items()
                     if not np.array_equal(source, target) and check_structure(source, reference))
    if len(matches) != 1 or library[matches[0]].shape != reference.shape:
        return fallback, {"route": "reference_unavailable", "matches": matches}
    original = library[matches[0]]
    codec, options = reference_codec(path)
    if codec == "unsupported":
        return fallback, {"route": "encoding_unsupported", "matches": matches}
    identity = jpeg_roundtrip(original, options) if codec == "jpeg" else original
    if np.array_equal(identity, reference):
        return target, {"route": "identity", "matches": matches}
    table, receipt = basis.fit(original, reference)
    return (fallback if table is None else render(target, table)), {"matches": matches, **receipt}


def lutbench_inputs(root, frozen, receipts):
    for label, donor in DONORS.items():
        target_path = root / "input" / f"{label}-original.png"
        target = checked_rgb(target_path, frozen["crops"][label]["original"])
        for look in LOOKS:
            name = f"{label}-{look}"
            path = root / "input" / f"{donor}-{look}.png"
            reference = checked_rgb(path, frozen["crops"][donor][look])
            method = frozen["fits"][name]["single"]
            if method["accepted"]:
                fallback = checked_rgb(root / f"{name}-single.png", method["sha256"])
            else:
                ref = receipts["exports"]["13"]["outputs"][label][look]
                fallback = checked_rgb(root / "13" / "cases" / label / f"{look}.png", ref["output"])
            yield name, target, reference, path, fallback


def old_positive(metrics):
    if not qualify_positive(metrics):
        return False
    return metrics["candidate"]["whole"]["mae"] <= metrics["previous"]["whole"]["mae"] + .25


def published_positive(candidate, frozen):
    whole = candidate["whole"]
    if "single" not in frozen or not whole["available"] or whole["mae"] > 3:
        return False
    return all(whole["mae"] <= frozen[base]["whole"]["mae"] - .25 for base in ("single", "half"))


def portrait_positive(candidate):
    return all(row["available"] and row["mae"] <= 3
               and (row["projection"] is None or .75 <= row["projection"] <= 1.25)
               for row in candidate.values())


def run(base, out, reverse):
    started = monotonic()
    cv2.setNumThreads(1)
    torch.set_num_threads(4)
    sources = checked_receipts(base)
    repid, receipt, warm, warm_inputs, _ = sources
    prior_path = base / "reference-original-library-a"
    prior = checked_json(prior_path / "results.json", PREVIOUS)
    fixed_path = base / "certified-library-look-a"
    fixed = checked_json(fixed_path / "results.json", CERTIFIED)
    gallery = base / "lutbench-published-look-run-a"
    published = checked_json(gallery / "results.json", LUTBENCH)
    gallery_receipt = checked_json(gallery / "render-receipt.json", LUT_RECEIPT)
    library = {name: repid_frame(repid, receipt, name, "original") for name, _ in PAIRS}
    for name in SOURCES:
        library[name] = checked_rgb(warm / "inputs" / name / "png/base-off.png",
                                    warm_inputs[name]["png"]["base-off"]["input"])
    gallery_library = {name: checked_rgb(gallery / "input" / f"{name}-original.png", item["original"])
                       for name, item in published["crops"].items()}
    tables, _, _ = read_tables(base / "openstill-look-intake-source")
    if reverse:
        library = dict(reversed(list(library.items())))
        gallery_library = dict(reversed(list(gallery_library.items())))
        tables = dict(reversed(list(tables.items())))
    basis = FitBasis(tables)
    out.mkdir()
    rendered, gallery_rendered = {}, {}
    for label, role, target, ref, _, _, path in inputs(sources):
        # The hidden-preset positive must never fall back to the exact recipe output.
        if role == "base-on":
            fallback = checked_rgb(prior_path / label / f"{role}.png", prior["render"][label][role]["sha256"])
        else:
            row = fixed["decisions"][label][role]
            fallback = checked_rgb(fixed_path / label / f"{role}.png", row["candidate_sha256"])
        frame, extra = grade(target, ref, library, path, basis, fallback)
        folder = out / label
        folder.mkdir(exist_ok=True)
        rendered.setdefault(label, {})[role] = {
            "sha256": save(folder / f"{role}.png", frame), "decision": extra,
            "fallback_equal": bool(np.array_equal(frame, fallback)),
        }
        if monotonic() - started > BUDGET:
            raise TimeoutError("Exceeded rendering budget")
    for label, target, ref, path, fallback in lutbench_inputs(gallery, published, gallery_receipt):
        frame, extra = grade(target, ref, gallery_library, path, basis, fallback)
        gallery_rendered[label] = {"sha256": save(out / f"{label}.png", frame), "decision": extra,
                                   "fallback_equal": bool(np.array_equal(frame, fallback))}
    json_to(out / "render-receipt.json", {"controlled": rendered, "published": gallery_rendered})

    controlled, gallery_rows = {}, {}
    for label, role, target, ref, _, _, _ in inputs(sources):
        folder = out / label
        goal = prior["scores"][label]["scenes"][role]
        desired = checked_rgb(prior_path / label / f"desired-{role}.png", goal["expected_sha256"])
        actual = checked_rgb(folder / f"{role}.png", rendered[label][role]["sha256"])
        masks = {zone: checked_rgb(prior_path / label / f"area-{zone}.png",
                                    digest(prior_path / label / f"area-{zone}.png"))[..., 0] > 0
                 for zone in prior["scores"][label]["coverage"]}
        metrics = {k: goal["metrics"][k] for k in ("13", "half")}
        metrics.update(previous=goal["metrics"]["candidate"],
                       candidate={zone: measure(actual, target, desired, mask) for zone, mask in masks.items()})
        positive = role in ("base-on", "plus25")
        passed = ((old_positive(metrics) if role == "plus25" else qualify_positive(metrics))
                  and rendered[label][role]["decision"]["route"] == "basis_replay") if positive else None
        controlled.setdefault(label, {})[role] = {"gate": passed, "metrics": metrics}
        if positive or role == "captured-off":
            panel(folder / f"compare-{role}.png", {
                role: {"reference": ref, "target": target, "basis": actual, "expected": desired}})
        if monotonic() - started > BUDGET:
            raise TimeoutError("Exceeded scoring budget")

    for label, target, ref, _, fallback in lutbench_inputs(gallery, published, gallery_receipt):
        name, state = label.split("-")
        truth = finish_spatial(target, checked_rgb(gallery / "input" / f"{label}.png", published["crops"][name][state]), STRENGTH)
        actual = checked_rgb(out / f"{label}.png", gallery_rendered[label]["sha256"])
        with np.load(gallery / label / "regions.npz", allow_pickle=False) as masks:
            candidate = {area: measure_lutbench(actual, target, truth, mask) for area, mask in masks.items()}
        older = published["scores"][label]
        passed = gallery_rendered[label]["decision"]["route"] == "basis_replay" and published_positive(candidate, older)
        gallery_rows[label] = {"gate": passed, "portrait_regions_ok": portrait_positive(candidate)
                               if name == "portrait" else None, "metrics": candidate,
                               "baselines": {arm: rows["whole"]["mae"] for arm, rows in older.items()}}
        panel(out / f"compare-{label}.png", {
            label: {"reference": ref, "target": target, "previous": fallback, "basis": actual, "expected": truth}})
    positives = [row["gate"] for group in controlled.values() for row in group.values() if row["gate"] is not None]
    relights = {label: rows["captured-off"]["decision"]["route"] for label, rows in rendered.items()
                if "captured-off" in rows}
    photos = [row for label, row in gallery_rows.items() if label.startswith("portrait")]
    published_passes = sum(row["gate"] for row in gallery_rows.values())
    result = {"enabled_tables": len(basis.names), "controlled_positive_passes": sum(positives),
              "controlled_positive_cases": len(positives), "published_passes": published_passes,
              "new_relights": sum(route == "basis_replay" for route in relights.values()), "relights": relights,
              "passed": all(positives) and published_passes >= 4
              and all(row["gate"] and row["portrait_regions_ok"] for row in photos)
              and all(route != "basis_replay" for route in relights.values()),
              "controlled": controlled, "published": gallery_rows}
    json_to(out / "results.json", result)
    print(f"{monotonic()-started:.2f}s, controlled {sum(positives)}/{len(positives)}, "
          f"published {published_passes}/6, relight mistakes {result['new_relights']}.", flush=True)


if __name__ == "__main__":
    parser = ArgumentParser(description=__doc__)
    parser.add_argument("base", type=Path)
    parser.add_argument("out", type=Path)
    parser.add_argument("--reverse", action="store_true")
    args = parser.parse_args()
    run(args.base, args.out, args.reverse)
