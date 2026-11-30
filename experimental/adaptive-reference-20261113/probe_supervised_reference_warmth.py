"""Read a signed local warmth change from one finished reference, with source holdout."""

from argparse import ArgumentParser
from hashlib import sha256
import json
from pathlib import Path
from time import monotonic

import cv2
import numpy as np
import torch

from dense_anchor_model import DenseAnchorModel
from probe_reference_warmth_localization import AXIS, digest_pixels, evaluate, lab, load_conditions, oracle, overlay, proposal, thumbnail
from probe_target_mirror_chroma import checked_json, checked_rgb, digest, json_to, panel, save

PRIOR = "reference-warmth-localization-b"
PRIOR_SHA = "0f32b77e5e7f8f0f3c14c8a0f3214e15448c8474b3851f48a02a2cdb032b017e"
GROUPS_SHA = "cd3d86a8f32166b121ff83094f4e469934ae696fbdea801bf07786627f9390e4"
SOURCES = ("mit", "beyond_rgb", "gros", "fau")
ARMS = {"color": 1, "visual": 2}
REGULARIZATION = .10
BUDGET_SECONDS = 240


def source(case):
    section, name = case.split("/")
    if section == "wall":
        return name
    return "fau" if section == "fau" else "gros"


def index(conditions):
    pictures, groups, owners = {}, {}, {}
    for case, lights in conditions.items():
        groups[case] = {}
        for light, pair in lights.items():
            identities = []
            for image in pair:
                key = digest_pixels(image)
                identities.append(key)
                if owners.setdefault(key, source(case)) != source(case):
                    raise ValueError("The same reference cannot cross source folds")
                if key not in pictures:
                    pictures[key] = thumbnail(image)
            groups[case][light] = identities
    if len(pictures) != 44 or len(groups) != 11 or sum(map(len, groups.values())) != 22:
        raise ValueError("Changed reference cohort")
    return pictures, groups, owners


def describe(model, pictures):
    features = {}
    for key, photo in sorted(pictures.items()):
        vectors, _, (rows, columns), _ = model.extract(photo)
        block = cv2.resize(lab(photo), (columns, rows), interpolation=cv2.INTER_AREA)
        bands = [block] + [block - cv2.boxFilter(block, -1, (k, k), borderType=cv2.BORDER_REFLECT_101) for k in (3, 7)]
        color = np.concatenate(bands, axis=-1).reshape(rows * columns, -1)
        features[key] = ((rows, columns), (color, vectors.cpu().numpy()))
    return features


def train_labels(train_groups, pictures, features):
    classes, labels = {}, {}
    for case, lighting in train_groups.items():
        local = not case.startswith("film/")
        for before, after in lighting.values():
            for key, positive in ((before, False), (after, local)):
                identity = before if positive else None
                if key in classes:
                    if classes[key] != identity:
                        raise ValueError("A duplicate input has different edit supervision")
                    continue
                classes[key] = identity
                rows, columns = features[key][0]
                count = rows * columns
                if not positive:
                    labels[key] = (np.zeros((count, 2)), np.full(count, 1 / count))
                    continue
                first, second = pictures[before], pictures[after]
                region, direction, _ = oracle(first, second)
                if direction is None or not region.any() or region.all():
                    raise ValueError("A positive training reference has no isolated core")
                delta = lab(second)[..., 1:] - lab(first)[..., 1:]
                grid = cv2.resize(delta, (columns, rows), interpolation=cv2.INTER_AREA).reshape(count, 2)
                coverage = cv2.resize(region.astype(np.float64), (columns, rows), interpolation=cv2.INTER_AREA).ravel()
                importance = .5 * (coverage / coverage.sum() + (1 - coverage) / np.sum(1 - coverage))
                labels[key] = grid, importance
    return labels


def ridge(feature_blocks, targets, importance):
    weights = importance / importance.sum()
    columns, means, scales = [], [], []
    for block in feature_blocks:
        average = weights @ block
        centered = block - average
        scale = np.maximum(np.sqrt(weights @ (centered * centered)), 1e-3) * np.sqrt(block.shape[1])
        columns.append(centered / scale)
        means.append(average)
        scales.append(scale)
    design = np.concatenate(columns, axis=1)
    bias = weights @ targets
    system = design.T @ (weights[:, None] * design) + REGULARIZATION * np.eye(design.shape[1])
    matrix = np.linalg.solve(system, design.T @ (weights[:, None] * (targets - bias)))
    return means, scales, matrix, bias


def predict(descriptor, fit):
    means, scales, matrix, bias = fit
    design = np.concatenate([(block - mean) / scale for block, mean, scale in zip(descriptor, means, scales, strict=True)], axis=1)
    return design @ matrix + bias


def fit_folds(out, pictures, groups, owners, features):
    results, folds = {}, {}
    folder = out / "predictions"
    folder.mkdir()
    for heldout in SOURCES:
        training = {case: refs for case, refs in groups.items() if source(case) != heldout}
        train_labels_by_id = train_labels(training, pictures, features)
        fit_keys = sorted(train_labels_by_id)
        test_keys = sorted(key for key, origin in owners.items() if origin == heldout)
        if set(fit_keys) != set(pictures) - set(test_keys):
            raise ValueError("Fold fitting does not use exactly the other sources")
        group_sizes = {origin: sum(owners[key] == origin for key in fit_keys) for origin in SOURCES if origin != heldout}
        weights = np.concatenate([train_labels_by_id[key][1] / group_sizes[owners[key]] for key in fit_keys])
        targets = np.concatenate([train_labels_by_id[key][0] for key in fit_keys])
        input_features = [np.concatenate([features[key][1][index] for key in fit_keys]) for index in range(2)]
        fitted = {arm: ridge(input_features[:blocks], targets, weights) for arm, blocks in ARMS.items()}
        folds[heldout] = dict(training=fit_keys, evaluated=test_keys, training_counts=group_sizes,
                              coefficients={arm: sha256(model[2].tobytes()).hexdigest() for arm, model in fitted.items()})
        for key in test_keys:
            grid, descriptors = features[key]
            rows, columns = pictures[key].shape[:2]
            results[key] = {}
            for arm, blocks in ARMS.items():
                fitted_field = predict(descriptors[:blocks], fitted[arm]).reshape((*grid, 2))
                field = cv2.resize(fitted_field, (columns, rows), interpolation=cv2.INTER_LINEAR)
                mask, row = proposal(field @ AXIS, field)
                results[key][arm] = dict(row, sha256=save(folder / f"{key}-{arm}.png", mask.astype(np.uint8)*255),
                                         field_sha256=sha256(field.tobytes()).hexdigest())
    return results, folds


def score(out, pictures, groups, predictions, legacy):
    summary = {arm: {} for arm in ARMS}
    losses = {arm: [] for arm in ARMS}
    details = {}
    for case, lighting in groups.items():
        category = case.split("/")[0]
        details[case] = {}
        for lamp, (before, after) in lighting.items():
            fixed, edited = pictures[before], pictures[after]
            truth, direction, _ = oracle(fixed, edited) if category != "film" else (None, None, None)
            if category != "film" and direction is None:
                raise ValueError("A held-out registered edit lost its scoring core")
            reference = legacy["scores"][case][lamp]["arms"]["multiscale"]["detail"]
            board = {"inputs": {"off": fixed, "on": edited}}
            records = {}
            for arm in ARMS:
                off, on = (predictions[key][arm] for key in (before, after))
                masks = [checked_rgb(out/"predictions"/f"{key}-{arm}.png", predictions[key][arm]["sha256"])[..., 0] > 0
                         for key in (before, after)]
                localized = evaluate(on, masks[1], truth, direction) if truth is not None else None
                counts = summary[arm].setdefault(category, {"off": {}, "on": {}, "localized": {}})
                counts["off"][before] = off["accepted"]
                counts["on"][after] = on["accepted"]
                if localized is not None:
                    counts["localized"][after] = localized["passes"]
                    if reference["passes"] and not localized["passes"]:
                        losses[arm].append(after)
                records[arm] = dict(off_accepted=off["accepted"], on_accepted=on["accepted"], localization=localized)
                board[arm] = dict(off=overlay(fixed, masks[0]), on=overlay(edited, masks[1]))
            if truth is not None:
                board["offline known"] = {"on": overlay(edited, truth, True)}
            tag = case.replace("/", "-")
            details[case][lamp] = dict(records=records, board=panel(out/f"{tag}-{lamp}.png", board))

    counts = {arm: {suite: {kind: {"yes": sum(values.values()), "total": len(values)}
                             for kind, values in choices.items()} for suite, choices in groups_by_arm.items()}
              for arm, groups_by_arm in summary.items()}

    def fraction(cell):
        return cell["yes"] / cell["total"]

    gates = {arm: {suite: fraction(rows["off"]) <= .25 and (
                  fraction(rows["on"]) <= .25 if suite == "film" else fraction(rows["localized"]) >= .75)
                  for suite, rows in suites.items()} for arm, suites in counts.items()}
    return details, counts, gates, {arm: sorted(set(keys)) for arm, keys in losses.items()}


def test_ridge():
    x = np.arange(-1, 2., dtype=np.float64)[:, None]
    constant = np.array([2., -3.])
    y = np.broadcast_to(constant, (3, 2))
    fit = ridge([x], y, np.ones(3))
    if not np.allclose(predict([x + 10], fit), y):
        raise ValueError("A constant fitted target must stay constant")
    expected = np.array([[1.], [-2.]])
    fit = ridge([x], x @ expected.T, np.ones(3))
    if not np.allclose(predict([x], fit), x @ expected.T / (1 + REGULARIZATION)):
        raise ValueError("Scaled ridge failed on an exactly linear control")


def run(base, out):
    began = monotonic()
    test_ridge()
    cv2.setNumThreads(1)
    torch.set_num_threads(3)
    torch.backends.cuda.matmul.allow_tf32 = False
    torch.backends.cudnn.allow_tf32 = False
    pictures, groups, owners = index(load_conditions(base))
    registry = json.dumps(groups, sort_keys=True, separators=(",", ":")).encode()
    if sha256(registry).hexdigest() != GROUPS_SHA:
        raise ValueError("The archived scoring source or condition changed")
    model = DenseAnchorModel()
    out.mkdir()
    features = describe(model, pictures)
    predictions, folds = fit_folds(out, pictures, groups, owners, features)
    receipt = out / "prediction-receipt.json"
    json_to(receipt, dict(groups=groups, owners=owners, folds=folds, predictions=predictions))
    legacy = checked_json(base/PRIOR/"results.json", PRIOR_SHA)
    details, counts, gates, losses = score(out, pictures, groups, predictions, legacy)
    passes = {arm: all(gates[arm].values()) and not losses[arm] for arm in ARMS}
    visual_improvement = sum(gates["visual"].values()) > sum(gates["color"].values())
    chosen = "color" if passes["color"] else ("visual" if passes["visual"] and visual_improvement else None)
    if monotonic() - began > BUDGET_SECONDS:
        raise TimeoutError("Exceeded four-minute budget")
    file = Path(__file__)
    json_to(out/"results.json", dict(
        source_sha256=digest(file), protocol_sha256=digest(file.with_name("supervised-reference-warmth-protocol.md")),
        prior_sha256=PRIOR_SHA, model=model.provenance, receipt_sha256=digest(receipt),
        criteria=gates, scores=details, totals=counts, legacy_multiscale=legacy["counts"]["multiscale"],
        lost_localizations={arm:len(keys) for arm,keys in losses.items()}, chosen_for_render=chosen))
    print(counts, gates, "chosen for render:", chosen, flush=True)
    print(f"Elapsed {monotonic() - began:.2f} seconds", flush=True)


if __name__ == "__main__":
    parser = ArgumentParser(description=__doc__)
    parser.add_argument("base", type=Path)
    parser.add_argument("out", type=Path)
    run(**vars(parser.parse_args()))
