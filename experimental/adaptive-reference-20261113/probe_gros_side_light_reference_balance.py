"""Compare preset transfer after reducing asymmetric face luminance in the reference."""

from argparse import ArgumentParser
from pathlib import Path
from time import monotonic

import cv2
import numpy as np
import torch

from probe_arri_sdr_renderability import transforms
from probe_arri_shared_look import metrics
from probe_gros_film_b_cross import FILM, error
from probe_gros_local_editor_channel import serving
from probe_gros_portrait_light_transfer import masks
from probe_gros_side_light import REGION_HASH, apply_film
from probe_reference_relative_cast import encoded, linear
from probe_target_mirror_chroma import STRENGTH, checked_json, checked_rgb, digest, json_to, panel, save
from probe_warmth_development_workbench import Case, Picture, export_cases, read_export, record_routes, research13, stable
from segment import LABELS, SHA256 as FACE_SHA, Segmenter
from spatial_render import finish_spatial


SIDE_REPORT = "de57b22ab8938f80c5f9c220224728f10b966fb4f245bd31ae3d09c1c3be43f7"
FILM_REPORT = "4413ee3468586d3ab5e715013c5e86d9c24412781e8385e75d5664b6e50df260"
NO_FACE_SHA = "540b06eb81d9aa336a849689bac5e69bcc4385afd855b1f98e78e039c1d549f4"
PAIRS = (("01", "02"), ("02", "03"), ("03", "01"))
ANGLES = ("angle-2", "angle-6")
STATES = ("off", "on")
KEYS = tuple(f"{angle}-{state}" for angle in ANGLES for state in STATES)
LUMA = np.array((.2126, .7152, .0722))


def balance(image, face):
    hard = (face >= .7).astype(np.uint8)
    n, components, stats, _ = cv2.connectedComponentsWithStats(hard, connectivity=8)
    if n < 2:
        return image, {"status": "no_face"}
    label = int(1 + np.argmax(stats[1:, cv2.CC_STAT_AREA]))
    x, y, width, height, count = map(int, stats[label])
    detail = {"box": [x, y, width, height], "face_pixels": count,
              "component_fraction": count / int(hard.sum())}
    if count < 512 or detail["component_fraction"] < .90 or min(width, height) < 32:
        return image, {**detail, "status": "poor_face_support"}

    index = np.s_[y:y+height, x:x+width]
    crop = image[index]
    pixels = linear(crop)
    luminance = pixels @ LUMA
    x_norm = np.broadcast_to(np.linspace(-1., 1., width), luminance.shape)
    y_norm = np.linspace(0., 1., height)[:, None]
    valid = ((components[index] == label) & (luminance >= .012) & (crop.max(-1) <= 239)
             & (y_norm >= .35) & (y_norm <= .65))
    sides = [valid & (x_norm >= left) & (x_norm <= right) for left, right in ((-.75, -.2), (.2, .75))]
    detail["samples"] = [int(mask.sum()) for mask in sides]
    if min(detail["samples"]) < 128:
        return image, {**detail, "status": "asymmetric_support"}
    before = [float(np.median(np.log(luminance[mask]))) for mask in sides]
    difference = before[0] - before[1]
    detail["log_left_right_before"] = difference
    if abs(difference) < .15:
        return image, {**detail, "status": "small_difference"}

    left, right = [float(np.median(x_norm[mask])) for mask in sides]
    slope = (before[1] - before[0]) / (right - left)
    scale = np.exp(np.clip(-slope * x_norm, -np.log(2.), np.log(2.)))
    weight = np.clip((face[index] - .50) / .25, 0., 1.)
    multiplier = 1 + weight * (scale - 1)
    capped = np.minimum(multiplier, 1. / np.maximum(pixels.max(-1), 1e-8))
    corrected = image.copy()
    corrected[index] = encoded(pixels * capped[..., None])
    after_luminance = linear(corrected[index]) @ LUMA
    after = [float(np.median(np.log(after_luminance[mask]))) for mask in sides]
    return corrected, {**detail, "status": "balanced", "log_left_right_after": after[0]-after[1],
                       "maximum_gain": float(capped.max()), "minimum_gain": float(capped.min()),
                       "pixels_changed": int(np.any(corrected != image, axis=-1).sum())}


def controls():
    y, x = np.mgrid[:150, :150]
    shade = .4 * np.exp(.45 * (2 * x / 149 - 1))
    image = encoded(shade[..., None] * np.array([1., .78, .63]))
    face = ((x >= 8) & (x < 142) & (y >= 8) & (y < 142)).astype(np.float32)
    corrected, measurement = balance(image, face)
    np.testing.assert_array_equal(corrected[face == 0], image[face == 0])
    np.testing.assert_array_equal(balance(image, np.zeros_like(face))[0], image)
    if measurement["status"] != "balanced" or abs(measurement["log_left_right_after"]) > .10:
        raise ValueError("Could not recover the synthetic smooth gradient")
    return measurement


def prepare(base, destination):
    capture_root = base / "gros-side-light-test-a"
    capture = checked_json(capture_root / "report.json", SIDE_REPORT)
    archive = base / "gros-film-b-cross-v2"
    inputs = checked_json(archive / "results.json", FILM_REPORT)["inputs"]
    src = base / "arri-second-film-assets-v1/second-film.cube"
    if digest(src) != FILM:
        raise ValueError("Fixed Film B transform changed")
    processor = transforms(src)
    files = destination / "inputs"
    files.mkdir()
    segmenter = Segmenter()
    lab = LABELS.index("face_skin")
    cases, with_balance, logs = {}, {}, {}
    try:
        room = checked_rgb(base / "shared-warm-look-shading-bend-a/inputs/mit/target.png", NO_FACE_SHA)
        untouched, no_face = balance(room, segmenter.predict(room)[0][..., lab])
        np.testing.assert_array_equal(untouched, room)
        for target, donor in PAIRS:
            folder = files / f"{target}-from-{donor}"
            folder.mkdir()
            picture = Picture(archive / f"{target}-cold-off.png", inputs[f"{target}-cold"]["hashes"]["off"])
            raw_refs, balanced_refs, records = {}, {}, {}
            for angle in ANGLES:
                source = capture["results"][donor]["states"][f"{donor}-{angle}"]
                raw = checked_rgb(capture_root / f"{donor}-{angle}-original.png", source["original_png"])
                edited, clip = apply_film(raw, processor)
                for state, ref in (("off", raw), ("on", edited)):
                    role = f"{angle}-{state}"
                    ordinary = folder / f"raw-{role}.png"
                    candidate = folder / f"balanced-{role}.png"
                    fixed, details = balance(ref, segmenter.predict(ref)[0][..., lab])
                    raw_refs[role] = Picture(ordinary, save(ordinary, ref))
                    balanced_refs["balance-"+role] = Picture(candidate, save(candidate, fixed))
                    records[role] = {**details, "baseline": raw_refs[role].sha256,
                                     "candidate": balanced_refs["balance-"+role].sha256,
                                     "film_reference_clip": clip if state == "on" else None}
            case = f"{target}-from-{donor}"
            cases[case] = Case(picture, raw_refs, {})
            with_balance[case] = Case(picture, raw_refs | balanced_refs, {})
            logs[case] = records
    finally:
        segmenter.close()
    return cases, with_balance, logs, inputs, no_face


def measures(target, truth, images, areas):
    report = {}
    for name, area in areas.items():
        views = {angle: metrics(target, truth, *(images[f"{angle}-{state}"] for state in STATES), area)
                 for angle in ANGLES}
        spreads = {state: error(*(images[f"{angle}-{state}"][area] for angle in ANGLES)) for state in STATES}
        report[name] = {"views": views, "spreads": spreads,
                        "passed": max(spreads.values()) <= 3 and all(
                            view["passed"] and view["off_matches_original_mae"] <= 3
                            and view["on_matches_authored_mae"] <= 3 for view in views.values())}
    return report


def read_views(out, receipt, model, name, shape, prefix=""):
    folder = out / model / "cases" / name
    r = receipt[model]
    views = {role: read_export(folder / f"{prefix}{role}.png",
                               r["outputs"][name][prefix+role]["output"], shape) for role in KEYS}
    return views


def required_guard(baseline, candidate):
    regressions, losses = [], []
    for name, region in baseline.items():
        if region["passed"] and not candidate[name]["passed"]:
            losses.append(name)
        for angle, view in region["views"].items():
            for metric in ("off_matches_original_mae", "on_matches_authored_mae"):
                worse_by = candidate[name]["views"][angle][metric] - view[metric]
                if worse_by > 1.:
                    regressions.append({"region": name, "angle": angle, "metric": metric, "increase": worse_by})
    return losses, regressions


def compare(out, archive, cases, ledger, variant, receipts, settings):
    results = {}
    panels = out / "comparisons"
    panels.mkdir()
    for name, case in cases.items():
        target_id = name.split("-from-")[0]
        target = checked_rgb(case.target.path, case.target.sha256)
        for model, receipt in receipts.items():
            same = read_export(out / model / f"identity-{case.target.sha256}.png",
                               receipt["identities"][case.target.sha256], target.shape)
            np.testing.assert_array_equal(same, target)
        edited = checked_rgb(archive / f"{target_id}-cold-on.png", variant[f"{target_id}-cold"]["hashes"]["on"])
        expected = finish_spatial(target, edited, STRENGTH)
        zones = masks(ledger[target_id]["cold"], ledger["screen"], target.shape[:2])
        old = read_views(out, receipts, "13", name, target.shape)
        paths = {
            "1.3": read_views(out, receipts, "stable", name, target.shape),
            "13": old,
            "13_half": {role: finish_spatial(target, frame, .5) for role, frame in old.items()},
            "balanced": read_views(out, receipts, "13", name, target.shape, "balance-"),
        }
        scores = {method: measures(target, expected, renders, zones) for method, renders in paths.items()}
        losses, regressions = required_guard(scores["13"], scores["balanced"])
        full = {method: all(row["passed"] for row in regions.values()) for method, regions in scores.items()}
        active = all(any(settings[name][f"{angle}-{state}"].get("pixels_changed", 0) > 0 for state in STATES)
                     for angle in ANGLES)
        full["balanced"] &= active
        report_panel = {
            role: {"reference": checked_rgb(case.references[role].path, case.references[role].sha256),
                   "target": target, "13": old[role], "balanced": paths["balanced"][role],
                   "expected": expected if role.endswith("-on") else target}
            for role in KEYS
        }
        results[name] = {"scores": scores, "pass": full, "both_angles_balanced": active,
                         "lost": losses, "regressions": regressions,
                         "panel": panel(panels / f"{name}.png", report_panel)}
    return results


def run(base, out):
    started = monotonic()
    torch.set_num_threads(4)
    cv2.setNumThreads(1)
    if STRENGTH != .8:
        raise ValueError("Expected fixed 80 percent")
    ledger = checked_json(Path(__file__).with_name("gros-portrait-light-regions.json"), REGION_HASH)
    out.mkdir()
    synthetic = controls()
    raw, patched, adjustments, inputs, background = prepare(base, out)
    receipts = {}
    for name, factory, cases in (("stable", stable, raw), ("13", research13, patched)):
        sub = out / name
        sub.mkdir()
        with serving(factory(sub / "session")) as server:
            receipt = export_cases(server, sub, cases)
            record_routes(sub / "session", receipt)
        receipts[name] = receipt
    json_to(out / "exports.json", receipts)
    results = compare(out, base / "gros-film-b-cross-v2", raw, ledger, inputs, receipts, adjustments)
    totals = {method: sum(row["pass"][method] for row in results.values()) for method in next(iter(results.values()))["pass"]}
    passed = (totals["balanced"] >= 2 and totals["balanced"] > max(totals["13"], totals["13_half"])
              and all(not row["lost"] and not row["regressions"] for row in results.values()))
    if monotonic() - started > 240:
        raise TimeoutError("The frozen workbench comparison exceeded four minutes")
    json_to(out / "report.json", {
        "side_report": SIDE_REPORT, "film_report": FILM_REPORT, "face_model": FACE_SHA,
        "synthetic": synthetic, "no_face": background, "adjustments": adjustments,
        "cases": results, "full_pass": totals, "passed": passed,
    })
    print(totals, flush=True)


if __name__ == "__main__":
    parser = ArgumentParser(description=__doc__)
    parser.add_argument("base", type=Path)
    parser.add_argument("output", type=Path)
    args = parser.parse_args()
    run(args.base, args.output)
