"""Compare equal-size warm and cold donor support in known-look replay."""

from argparse import ArgumentParser
from pathlib import Path
from time import monotonic

import numpy as np
from PIL import Image
from scipy.spatial import cKDTree

from probe_affine_lattice_look_replay import (
    INPUTS_SHA, RESULTS_SHA, coverage_metrics, load_case, render,
)
from probe_aligned_cubic_pilot import cubic_mapping, learn
from probe_global_warm_light_look_overlap import LIGHTS, score
from probe_native_portrait_lattice import palette
from probe_openstill_look_intake import apply_table, read_tables
from probe_gros_local_editor_cross import SIZE
from probe_gros_portrait_light_transfer import PHOTO_SHA
from probe_target_lamp_crossed_look import FAMILIES, TARGET_LAMPS, added_endpoints, mean_rgb_error
from probe_target_mirror_chroma import checked_json, checked_rgb, digest, json_to, panel, save
from reference_color_app.lut import apply_mapping
from triplet_color import to_srgb


ARMS = ("reference", "cold_donor", "warm_donor")
SAMPLES = 8192
MARGIN = 2
TIME_LIMIT = 240
LOOK = "golden-hour"


def checkerboard(rgb):
    y, x = np.ogrid[:rgb.shape[0], :rgb.shape[1]]
    return ((y//16 + x//16) % 2 == 0).ravel()


def spaced(indices, count):
    if len(indices) < count:
        raise ValueError(f"Expected at least {count} samples, found {len(indices)}")
    return indices[np.linspace(0, len(indices)-1, count, dtype=np.int64)]


def gather_donors(base, lut):
    root = base / "gros-portrait-light-input-v3"
    ledger = checked_json(root / "report.json", PHOTO_SHA)["photos"]
    result, receipts = {}, {}
    for lamp in ("cold", "warm"):
        key = f"01-{lamp}"
        checksum = ledger[key]["sha256"]
        path = root / f"{key}.jpg"
        if digest(path) != checksum:
            raise ValueError("Changed frozen donor photograph")
        with Image.open(path) as image:
            rgb, _ = to_srgb(image)
            before = np.asarray(rgb.resize(SIZE, Image.Resampling.LANCZOS))
        after = apply_table(before, lut)
        fit = np.flatnonzero(checkerboard(before))
        a, b = before.reshape(-1, 3), after.reshape(-1, 3)
        unique, offsets = np.unique(a[fit], axis=0, return_index=True)
        picked = fit[spaced(offsets, SAMPLES//2)]
        result[f"{lamp}_donor"] = (a[picked], b[picked])
        receipts[lamp] = {"source_sha256": checksum, "available_training_colors": len(unique)}
    return result, receipts


def partitions(before, after):
    selector = checkerboard(before)
    fit = spaced(np.flatnonzero(selector), SAMPLES)
    holdout = spaced(np.flatnonzero(~selector), SAMPLES//2)
    images = before.reshape(-1, 3), after.reshape(-1, 3)
    return (
        tuple(rgb[fit] for rgb in images),
        tuple(rgb[holdout] for rgb in images),
    )


def training_points(samples, arm, donors):
    if arm == "reference":
        return samples
    return tuple(np.concatenate((reference[::2], donor))
                 for reference, donor in zip(samples, donors[arm], strict=True))


def predict(family, path, parent, ledger, donors, reverse):
    references, originals = load_case(parent, family, ledger)
    palettes = {lamp: palette(img) for lamp, img in originals.items()}
    receipts, distance = {}, {}
    path.mkdir(parents=True)
    for lamp in reversed(LIGHTS) if reverse else LIGHTS:
        rows = partitions(references[f"{lamp}-off"], references[f"{lamp}-on"])
        fit, holdout = rows
        receipts[lamp], distance[lamp] = {}, {}
        for arm in reversed(ARMS) if reverse else ARMS:
            before, after = training_points(fit, arm, donors)
            weights = learn(before, after, np.ones(SAMPLES, dtype=bool), endpoint_margin=MARGIN)
            if weights is None:
                raise ValueError(f"Underdetermined cubic fit: {family}/{lamp}/{arm}")
            mapping = cubic_mapping(weights)
            validation = apply_mapping(holdout[0].reshape(1, -1, 3), mapping, 1).reshape(-1, 3)
            fit_error = float(np.abs(validation.astype(np.int16) - holdout[1]).mean())
            row = {
                "fit_pixels": len(before),
                "usable_per_channel": ((after > MARGIN) & (after < 255-MARGIN)).sum(axis=0).tolist(),
                "holdout_mae": fit_error, "admitted": fit_error <= 3, "outputs": {},
            }
            receipts[lamp][arm] = row
            if not row["admitted"]:
                continue
            tree = cKDTree(np.unique(before, axis=0))
            distance[lamp][arm] = {}
            for role, original in originals.items():
                colors, indices = palettes[role]
                image = render(original, colors, indices, mapping)
                row["outputs"][role] = save(path / f"{role}-{lamp}-{arm}.png", image)
                distances = tree.query(colors)[0]
                distance[lamp][arm][role] = distances[indices].reshape(original.shape[:2])
    return originals, receipts, distance


def read_masks(folder, hashes):
    masks = {}
    for zone, checksum in hashes.items():
        path = folder / f"region-{zone}.png"
        if digest(path) != checksum:
            raise ValueError("A frozen region changed")
        with Image.open(path) as file:
            masks[zone] = np.asarray(file) == 255
    return masks


def collect(parent, out, family, fixtures, old, masks):
    original, receipts, distance = fixtures
    scores, visuals = {}, {}
    for role, target in original.items():
        key = f"{family}/{role}"
        archived = old["cases"][key]
        expected = checked_rgb(parent / "offline" / key / "expected.png", archived["expected"])
        scores[role] = {}
        visuals[role] = {"target": target, "expected": expected}
        for arm in ARMS:
            frames = {f"{lamp}-off": target for lamp in LIGHTS}
            for lamp in LIGHTS:
                checksum = receipts[lamp][arm]["outputs"].get(role)
                if checksum is not None:
                    frames[f"{lamp}-on"] = checked_rgb(out / f"{role}-{lamp}-{arm}.png", checksum)
            if len(frames) != 4:
                scores[role][arm] = {"complete": False, "passed": False}
                continue
            visuals[role][arm] = frames["base-on"]
            results = score(target, expected, frames, masks)
            for zone, reading in results.items():
                area = masks[zone]
                reading["signed"] = {}
                reading["added_endpoints"] = {}
                reading["covered"] = {}
                for lamp in LIGHTS:
                    image = frames[f"{lamp}-on"]
                    reading["signed"][lamp] = mean_rgb_error(image, expected, area).tolist()
                    previous = archived["scores"]["paired"]["areas"][zone]["added_endpoints"][f"{lamp}-on"]
                    reading["added_endpoints"][lamp] = added_endpoints(target, image, area) - previous
                    reading["covered"][lamp] = coverage_metrics(image, expected, area, distance[lamp][arm][role])
                reading["passed"] = reading["passed"] and all(
                    row["on_matches_authored_mae"] <= 3 for row in reading["lights"].values()
                )
            scores[role][arm] = {"complete": True, "areas": results,
                                 "passed": all(row["passed"] for row in results.values())}
    return scores, visuals


def verify_gate(family, groups, old):
    first, second = (groups[role] for role in TARGET_LAMPS)
    evaluations = {}
    for arm in ARMS:
        left, right = first[arm], second[arm]
        if not (left["complete"] and right["complete"]):
            evaluations[arm] = {"passed": False}
            continue
        delta = 0.
        regressions = []
        for zone, a in left["areas"].items():
            b = right["areas"][zone]
            for lamp in LIGHTS:
                error = np.array(b["signed"][lamp]) - np.array(a["signed"][lamp])
                delta = max(delta, float(np.abs(error).mean()))
            for role, row in zip(TARGET_LAMPS, (a, b), strict=True):
                previous = old["cases"][f"{family}/{role}"]["scores"]["paired"]["areas"][zone]
                if previous["passed"] and (not row["passed"] or max(row["added_endpoints"].values()) > .02):
                    regressions.append(f"{role}/{zone}")
        evaluations[arm] = {
            "target_light_error": delta, "regressions": regressions,
            "passed": bool(left["passed"] and right["passed"] and delta <= 3 and not regressions),
        }
    return evaluations


def run(base, parent, out, reverse):
    started = monotonic()
    ledger = checked_json(parent / "inputs.json", INPUTS_SHA)
    tables, _, _ = read_tables(base / "openstill-look-intake-source")
    donors, sources = gather_donors(base, tables[LOOK])
    out.mkdir()
    output = {}
    for family in reversed(FAMILIES) if reverse else FAMILIES:
        output[family] = predict(family, out / family, parent, ledger[family], donors, reverse)
        if monotonic() - started > TIME_LIMIT:
            raise TimeoutError("Donor experiment exceeded time budget")
    json_to(out / "renders.json", {"donors": sources, "families": {
        name: output[name][1] for name in sorted(output)
    }})
    old = checked_json(parent / "results.json", RESULTS_SHA)
    groups = {}
    for family, fixture in sorted(output.items()):
        masks = read_masks(parent / "input" / family, ledger[family]["regions"])
        scores, visual = collect(parent, out / family, family, fixture, old, masks)
        verdict = verify_gate(family, scores, old)
        groups[family] = {
            "scores": scores, "verdicts": verdict, "board": panel(out / family / "compare.png", visual),
        }
        print(family, verdict, flush=True)
    condition = {}
    target = groups["gros"]["scores"]["target-relit"]
    if all(target[arm]["complete"] for arm in ("cold_donor", "warm_donor")):
        cold, warm = (target[name]["areas"]["cheek_right"] for name in ("cold_donor", "warm_donor"))
        condition["far_color_reduction"] = cold["covered"]["base"]["far_fraction"] - warm["covered"]["base"]["far_fraction"]
        condition["cheek_error_reduction"] = (cold["lights"]["base"]["on_matches_authored_mae"]
                                              - warm["lights"]["base"]["on_matches_authored_mae"])
    check = (condition.get("far_color_reduction", 0) >= .15 and
             condition.get("cheek_error_reduction", 0) >= .5 and
             all(group["verdicts"]["warm_donor"]["passed"] for group in groups.values()))
    if monotonic() - started > TIME_LIMIT:
        raise TimeoutError("Donor experiment exceeded time budget")
    path = Path(__file__)
    json_to(out / "results.json", {
        "groups": groups, "condition": condition, "advance": check,
        "driver": digest(path), "protocol": digest(path.with_name("paired-warm-color-support-protocol.md")),
    })
    print(condition, "advance:", check, f"seconds: {monotonic()-started:.2f}", flush=True)


if __name__ == "__main__":
    parser = ArgumentParser(description=__doc__)
    for name in ("base", "parent", "out"):
        parser.add_argument(name, type=Path)
    parser.add_argument("--reverse", action="store_true")
    args = parser.parse_args()
    run(args.base.absolute(), args.parent.absolute(), args.out.absolute(), args.reverse)
