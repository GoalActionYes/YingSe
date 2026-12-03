"""Measure how much shared-color reference edits can repair a target grade."""

from argparse import ArgumentParser
from dataclasses import dataclass
from pathlib import Path
from time import monotonic

import numpy as np
from PIL import Image

from probe_shared_look_rgb_bound import encode, mae, median_intervals, score
from probe_target_mirror_chroma import checked_json, checked_rgb, digest, json_to, panel, save
from spatial_render import finish_spatial


PUBLISHED = "d2ee780c5bc74bdadedae3cf255541020bf77c210fe15d4d2b99295924c37af2"
PUBLISHED_EXPORTS = "8d8e3fde82d46310e6b4e330b10816ff9e6d87628a3afb5e7f6e2daf6c909187"
GROS_INPUT = "e050a7f9b95283f3149fe58060ca3fd49f0548d849d41ee434c0521657f587af"
GROS_EXPORTS = "f068273d97f590e61d030611db798fd021f9722998199aa42e3cede4b73a36b4"
GROS_RESULT = "f318afbc633fb95c8c1c178f14e8e12c234255440ae0badde8c59c904e17d324"
PROTOCOL = Path(__file__).with_name("reference-edit-direction-overlap-protocol.md")


@dataclass
class Case:
    source: np.ndarray
    source_edit: np.ndarray
    target: np.ndarray
    baseline: np.ndarray
    read_truth_and_areas: object
    stable: np.ndarray | None = None


def authored_cases(base):
    root = base / "inretouch-published-grid-run-a"
    photo_root = base / "inretouch-published-grid-source-a"
    manifest = checked_json(root / "results.json", PUBLISHED)
    exports = checked_json(root / "render-receipt.json", PUBLISHED_EXPORTS)["workbench"]
    rows = {row["file"]: row for row in manifest["sources"]}

    def photo(name, style):
        file = f"{name}-{style}.jpg"
        return checked_rgb(photo_root / file, rows[file]["sha256"])

    def evaluate(target, style, original):
        expected = finish_spatial(original, photo(target, style), .8)
        with np.load(root / f"{target}-areas.npz", allow_pickle=False) as masks:
            areas = {key: masks[key] for key in masks.files}
        return expected, areas

    for name, donor in (("portrait", "snow"), ("snow", "portrait")):
        before = photo(donor, "natural")
        target = photo(name, "natural")
        for style in ("preset1", "preset4"):
            for subject in (name, donor):
                key = f"{subject}-{style}"
                geom = manifest["geometry"][key]
                if not geom["same_coordinates"] or max(map(abs, geom["shift"])) > 1:
                    raise ValueError(f"Failed geometry for frozen authored source {key}")
            after = finish_spatial(before, photo(donor, style), .8)
            photo_export = {version: checked_rgb(root / version / "cases" / name / f"{style}.png",
                                                 receipt["outputs"][name][style]["output"])
                            for version, receipt in exports.items()}
            yield f"{name}-{style}", Case(
                before, after, target, photo_export["13"],
                lambda name=name, style=style, target=target: evaluate(name, style, target),
                photo_export["stable"],
            )


def physical_cases(base):
    root = base / "target-lamp-crossed-look-a"
    archive = checked_json(root / "inputs.json", GROS_INPUT)["gros"]
    exports = checked_json(root / "exports.json", GROS_EXPORTS)["outputs"]
    prior = checked_json(root / "results.json", GROS_RESULT)["cases"]
    source_dir = root / "input/gros"

    def evaluate(key, original, on):
        truth = checked_rgb(root / "offline" / key / "expected.png", prior[key]["expected"]) if on else original
        areas = {}
        for label, sha in archive["regions"].items():
            path = source_dir / f"region-{label}.png"
            if digest(path) != sha:
                raise ValueError(f"Changed registered region: {label}")
            with Image.open(path) as file:
                areas[label] = np.array(file.convert("L")) != 0
        return truth, areas

    for target_lamp, entry in archive["target"].items():
        key = f"gros/{target_lamp}"
        target = checked_rgb(source_dir / f"{target_lamp}.png", entry["png"])
        for ref_lamp in ("base", "captured"):
            before = checked_rgb(source_dir / f"ref-{ref_lamp}-off.png", archive["reference"][f"{ref_lamp}-off"])
            edited = checked_rgb(source_dir / f"ref-{ref_lamp}-on.png", archive["reference"][f"{ref_lamp}-on"])
            applied = finish_spatial(before, edited, .8)
            for state in ("off", "on"):
                role = f"{ref_lamp}-{state}"
                baseline = checked_rgb(root / "normal/cases" / key / f"{role}.png", exports[key][role]["output"])
                yield f"gros-{target_lamp}-{role}", Case(
                    before, applied if state == "on" else before, target, baseline,
                    lambda key=key, target=target, on=state == "on": evaluate(key, target, on),
                )


def patch(source, edit, original, baseline):
    keys, low, high = median_intervals(encode(source), edit)
    target_codes = encode(original)
    idx = np.searchsorted(keys, target_codes)
    within = idx < len(keys)
    within[within] &= keys[idx[within]] == target_codes[within]
    changed = baseline.reshape(-1, 3).copy()
    changed[within] = low[idx[within]]
    frame = changed.reshape(original.shape)
    if np.array_equal(source, original) and np.array_equal(source, edit):
        np.testing.assert_array_equal(frame, original)
    return frame, within.reshape(original.shape[:2]), target_codes, idx, low, high


def warm_delta(before, after, mask=None):
    if mask is not None:
        before, after = before[mask], after[mask]
    change = np.subtract(after, before, dtype=np.int16).reshape(-1, 3).mean(axis=0)
    warm = float(change[0] - change[2])
    return {"rgb": change.tolist(), "red_minus_blue": warm, "weak": abs(warm) < 1}


def score_case(case, fitted, truth, areas, name, output):
    frame, shared, target_codes, idx, low, high = fitted
    original = case.target
    half = finish_spatial(original, case.baseline, .5)
    arm = {"original": original, "13": case.baseline, "13_half": half, "exact": frame}
    if case.stable is not None:
        arm["stable"] = case.stable
    scores, direction = {}, {}
    best = truth.copy()
    best[shared] = best_shared_values(truth[shared], shared, target_codes, idx, low, high)
    for label, region in areas.items():
        scores[label] = {version: score(image, original, truth, region) for version, image in arm.items()}
        shared_area = region & shared
        amount = int(shared_area.sum())
        old_error = np.abs(np.subtract(case.baseline[region & ~shared], truth[region & ~shared], dtype=np.int16)).sum()
        row = {"common": amount, "coverage": float(amount / region.sum()),
               "unseen_baseline_contribution": float(old_error / (3 * region.sum())),
               "region_source_bound": 0., "direction_available": amount >= 64,
               "target": warm_delta(original, truth, region),
               "13": warm_delta(original, case.baseline, region),
               "exact": warm_delta(original, frame, region)}
        if amount:
            optimal = best_shared_values(truth[shared_area], shared_area, target_codes, idx, low, high)
            raw_error = np.abs(np.subtract(optimal, truth[shared_area], dtype=np.int16)).sum()
            row["region_source_bound"] = float(raw_error / (3 * region.sum()))
        if row["direction_available"]:
            target_delta = np.subtract(truth[shared_area], original[shared_area], dtype=np.int16)
            projected = np.subtract(frame[shared_area], original[shared_area], dtype=np.int16)
            warmth_target = target_delta[:, 0] - target_delta[:, 2]
            warmth_reference = projected[:, 0] - projected[:, 2]
            supported = (np.abs(warmth_target) >= 2) & (np.abs(warmth_reference) >= 2)
            opposite = (np.sign(warmth_target[supported]) != np.sign(warmth_reference[supported]))
            row.update(common_target=warm_delta(original, truth, shared_area),
                       common_from_reference=warm_delta(original, frame, shared_area),
                       sign_support=int(supported.sum()), opposite=int(opposite.sum()))
        detail = scores[label]["exact"]
        gain = all(detail["mae"] <= min(scores[label][peer]["mae"] - .25, .95 * scores[label][peer]["mae"])
                   for peer in ("13", "13_half"))
        response = detail["projection"]
        row["pass"] = bool(detail["mae"] <= 3 and (response is None or .75 <= response <= 1.25)
                           and (name.endswith("-off") or gain))
        direction[label] = row
    return scores, direction, best


def best_shared_values(desired, mask, target_codes, idx, low, high):
    keep = mask.ravel()
    codes = target_codes[keep]
    if not len(codes):
        return np.empty((0, 3), dtype=np.uint8)
    _, values, _ = median_intervals(codes, desired)
    _, reverse = np.unique(codes, return_inverse=True)
    intervals = idx[keep]
    return np.clip(values[reverse], low[intervals], high[intervals])


def run(base, output, reverse):
    started = monotonic()
    output.mkdir()
    cases = dict((*authored_cases(base), *physical_cases(base)))
    simple = np.zeros((1, 2, 3), dtype=np.uint8)
    other = np.full_like(simple, 30)
    identity, common, *_ = patch(simple, simple, simple, other)
    assert np.array_equal(identity, simple) and common.all()
    receipts, rows, boards = {}, {}, {}
    for name in sorted(cases, reverse=reverse):
        case = cases[name]
        fitted = patch(case.source, case.source_edit, case.target, case.baseline)
        file = output / f"{name}-exact.png"
        receipts[name] = save(file, fitted[0])
    json_to(output / "exports.json", dict(sorted(receipts.items())))
    for name in sorted(cases, reverse=reverse):
        case = cases[name]
        fitted = patch(case.source, case.source_edit, case.target, case.baseline)
        before_truth = checked_rgb(output / f"{name}-exact.png", receipts[name])
        np.testing.assert_array_equal(before_truth, fitted[0])
        truth, areas = case.read_truth_and_areas()
        scores, direction, bound = score_case(case, fitted, truth, areas, name, output)
        rows[name] = {
            "source_direction": warm_delta(case.source, case.source_edit),
            "scores": scores, "direction": direction,
            "passes": all(part["pass"] for part in direction.values()),
            "best_with_target_answer": save(output / f"{name}-target-assisted.png", bound),
        }
        boards[name] = {"target": case.target, "13": case.baseline, "shared codes": before_truth,
                        "target-assisted": bound, "expected": truth}
        print(name, f"whole coverage {direction['whole']['coverage']:.3f}, "
              f"error {scores['whole']['exact']['mae']:.3f}", flush=True)
    panel_sha = panel(output / "compare.png", dict(sorted(boards.items())))
    json_to(output / "results.json", {
        "authored": PUBLISHED, "authored_exports": PUBLISHED_EXPORTS, "gros": GROS_INPUT,
        "gros_exports": GROS_EXPORTS, "gros_expected": GROS_RESULT, "protocol": digest(PROTOCOL),
        "cases": dict(sorted(rows.items())), "exports": digest(output / "exports.json"), "panel": panel_sha,
    })
    print(f"Elapsed {monotonic() - started:.2f}s", flush=True)


if __name__ == "__main__":
    cli = ArgumentParser(description=__doc__)
    cli.add_argument("base", type=Path)
    cli.add_argument("output", type=Path)
    cli.add_argument("--reverse", action="store_true")
    args = cli.parse_args()
    run(args.base, args.output, args.reverse)
