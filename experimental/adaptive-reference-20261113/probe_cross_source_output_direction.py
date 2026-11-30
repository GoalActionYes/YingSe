"""Compare diagonal and cross-channel calibration of normal 13 image exports."""
from argparse import ArgumentParser
from pathlib import Path
from time import monotonic

import numpy as np

from probe_global_warm_light_look_overlap import LIGHTS, cohorts
from probe_openstill_look_intake import apply_table, read_tables
from probe_partial_palette_transport import LOOKS, ROLES, grade
from probe_portrait_manual_reach import ORIGINAL_EXPORTS, ORIGINAL_RESULTS
from probe_target_mirror_chroma import STRENGTH, checked_json, digest, json_to, panel, save
from probe_warmth_development_workbench import read_export


PENALTY = 16.
BUDGET = 240
ARMS = ("diagonal", "full_matrix")


def inputs(base, history):
    fixtures = cohorts(base)
    images, identities = {}, {}
    for family, (_, _, target, _, _) in fixtures.items():
        row = history["outputs"][family]
        target_hash = history["targets"][family]
        archive = base / "partial-palette-transport-a"
        path = archive / "source" / family
        np.testing.assert_array_equal(read_export(path / "target.png", target_hash, target.shape), target)
        reference = {role: read_export(path / f"{role}.png", row[role]["reference"], target.shape)
                     for role in ROLES}
        output = {role: read_export(archive / "13/cases" / family / f"{role}.png", row[role]["output"], target.shape)
                  for role in ROLES}
        same_hash = history["identities"][target_hash]
        same = read_export(archive / "13" / f"identity-{target_hash}.png", same_hash, target.shape)
        np.testing.assert_array_equal(same, target)
        images[family] = dict(target=target, reference=reference, output=output, same=same)
        identities[family] = dict(source=target_hash, output=row, same=same_hash)
    return fixtures, images, identities


def state(role):
    return role.split("-", 1)[1]


def moments(group, frames, masks, tables):
    gram, product, target_sq = (np.zeros((3, 3)), np.zeros((3, 3)), 0.)
    target = frames["target"]
    matches = {look: apply_table(target, tables[look]) for look in LOOKS}
    for role, actual in frames["output"].items():
        kind = state(role)
        expected = matches.get(kind, target)
        expected_delta = np.subtract(expected, target, dtype=np.int16)
        input_delta = np.subtract(actual, target, dtype=np.int16)
        weight = (1 / (2 * len(LIGHTS)) if kind == "off" else
                  1 / (2 * len(LIGHTS) * len(LOOKS)))
        for name, region in masks.items():
            x, y = input_delta[region].astype(float), expected_delta[region].astype(float)
            if len(x) == 0:
                raise ValueError(f"Empty training region: {group}/{name}")
            factor = weight / (len(masks) * len(x))
            gram += (x.T @ x) * factor
            product += (x.T @ y) * factor
            target_sq += np.square(y).sum() * factor
    return gram, product, target_sq


def fit(training, moments_by_family):
    gram = np.mean([moments_by_family[x][0] for x in training], axis=0)
    product = np.mean([moments_by_family[x][1] for x in training], axis=0)
    target_sq = float(np.mean([moments_by_family[x][2] for x in training]))
    regularizer = PENALTY * np.eye(3)
    matrix = np.linalg.solve(gram + regularizer, product + regularizer)
    diagonal = np.diag((product.diagonal() + PENALTY) / (gram.diagonal() + PENALTY))
    weights = dict(zip(ARMS, (diagonal, matrix), strict=True))

    def record(value):
        data_loss = float(target_sq + np.trace(value.T @ gram @ value) - 2 * np.sum(value*product))
        objective = data_loss + PENALTY*np.square(value - np.eye(3)).sum()
        return dict(matrix=value.tolist(), objective=float(objective), data_loss=data_loss,
                    singular=np.linalg.svd(value, compute_uv=False).tolist())

    report = dict(training=training, gram=gram.tolist(), product=product.tolist(), target_sq=target_sq,
                  arms={name: record(value) for name, value in weights.items()})
    if report["arms"]["full_matrix"]["objective"] > report["arms"]["diagonal"]["objective"] + 1e-8:
        raise ValueError("Relaxing the diagonal constraint increased training objective")
    return weights, report


def calibrated(target, original, weights):
    delta = np.subtract(original, target, dtype=np.int16).astype(float)
    adjusted_delta = delta @ weights
    values = target + adjusted_delta
    support = (values < 0) | (values > 255)
    result = np.rint(np.clip(values, 0., 255.)).astype(np.uint8)
    return result, dict(clipped_fraction=float(support.any(axis=2).mean()),
                        delta_rms=float(np.sqrt(np.square(adjusted_delta).mean())),
                        pixel_rms=float(np.sqrt(np.square(np.subtract(result, target, dtype=float)).mean())))


def predict(out, photos, weights):
    rows = {}
    for family, inputs in photos.items():
        directory = out / family
        directory.mkdir()
        targets, baseline = inputs["target"], inputs["output"]
        rows[family] = {}
        for mode, matrix in weights[family].items():
            same, _ = calibrated(targets, inputs["same"], matrix)
            np.testing.assert_array_equal(same, targets)
            folder = directory / mode
            folder.mkdir()
            outputs = {}
            for role, frame in baseline.items():
                pixels, stats = calibrated(targets, frame, matrix)
                outputs[role] = dict(stats, hash=save(folder / f"{role}.png", pixels))
            rows[family][mode] = dict(same=save(folder / "same.png", same), outputs=outputs)
    return rows


def subchecks(result):
    checks = {}
    for name, region in result["areas"].items():
        for state, value in region["spreads"].items():
            checks[f"{name}/{state}/lamp"] = value <= 3
        for lamp, data in region["lights"].items():
            for key in ("off_matches_original_mae", "on_matches_authored_mae", "response_mae"):
                checks[f"{name}/{lamp}/{key}"] = data[key] <= 3
            if data["projection_required"]:
                checks[f"{name}/{lamp}/projection"] = data["projection"] is not None and .75 <= data["projection"] <= 1.25
    return checks


def evaluate(out, fixtures, photos, tables, rendered):
    reports = {}
    for family, (_, _, target, masks, _) in fixtures.items():
        baseline = photos[family]["output"]
        half = {name: np.rint((frame.astype(np.float32) + target)/2).astype(np.uint8)
                for name, frame in baseline.items()}
        arms = {"13": baseline, "half": half}
        for mode, records in rendered[family].items():
            path = out / family / mode
            arms[mode] = {role: read_export(path / f"{role}.png", row["hash"], target.shape)
                          for role, row in records["outputs"].items()}
        trace = {}
        for look in LOOKS:
            expected = apply_table(target, tables[look])
            labels = {f"{lamp}-{state}": f"{lamp}-{look if state == 'on' else state}"
                      for lamp in LIGHTS for state in ("off", "on")}
            cases = {mode: {label: frames[role] for label, role in labels.items()} for mode, frames in arms.items()}
            scores = {mode: grade(target, expected, frames, masks) for mode, frames in cases.items()}
            base_flags = subchecks(scores["13"])
            changes = {}
            for mode, metrics in scores.items():
                checks = subchecks(metrics)
                if checks.keys() != base_flags.keys():
                    raise ValueError("Calibration changed scored questions")
                changes[mode] = {
                    "gains": [flag for flag, passed in checks.items() if passed and not base_flags[flag]],
                    "losses": [flag for flag, passed in checks.items() if not passed and base_flags[flag]],
                }
            ref = {label: photos[family]["reference"][role] for label, role in labels.items()}
            board = panel(out / family / f"{look}.png",
                          {"target": {"original": target, "expected": expected}, "reference": ref, **cases})
            trace[look] = dict(quality=scores, changes=changes, board=board)
        reports[family] = trace
    return reports


def run(base, source, out):
    start = monotonic()
    if STRENGTH != .8:
        raise ValueError("Baseline strength must stay 80 percent")
    archive = base / "partial-palette-transport-a"
    history = checked_json(archive / "exports.json", ORIGINAL_EXPORTS)
    previous = checked_json(archive / "results.json", ORIGINAL_RESULTS)
    tables, table_records, _ = read_tables(source)
    if any(table_records[look] != previous["looks"][look] for look in LOOKS):
        raise ValueError("The original grading control changed")
    fixtures, photos, images = inputs(base, history)
    out.mkdir()
    summary = {family: moments(family, photos[family], row[3], tables) for family, row in fixtures.items()}
    models, fitting = {}, {}
    for held in photos:
        training = tuple(sorted(set(photos)-{held}))
        models[held], fitting[held] = fit(training, summary)
    json_to(out / "models.json", dict(fits=fitting, inputs=images))
    rendered = predict(out, photos, models)
    json_to(out / "renders.json", rendered)
    scoring = evaluate(out, fixtures, photos, tables, rendered)
    if monotonic() - start > BUDGET:
        raise TimeoutError("Color-direction calibration exceeded the fixed per-run budget")
    script = Path(__file__)
    json_to(out / "results.json", dict(
        model_sha=digest(out / "models.json"), render_sha=digest(out / "renders.json"),
        protocol_sha=digest(script.with_name("cross-source-output-direction-protocol.md")),
        script_sha=digest(script), receipts=[ORIGINAL_EXPORTS, ORIGINAL_RESULTS], scoring=scoring,
    ))


if __name__ == "__main__":
    parser = ArgumentParser(description=__doc__)
    for field in ("base", "source", "out"):
        parser.add_argument(field, type=Path)
    args = parser.parse_args()
    began = monotonic()
    run(args.base.absolute(), args.source.absolute(), args.out.absolute())
    print(f"Elapsed: {monotonic()-began:.2f} seconds")
