"""Measure matched physical warming and whole-image LUT edits in existing captures."""
from argparse import ArgumentParser
from pathlib import Path
from time import monotonic

import numpy as np
import torch

from probe_arri_shared_look import metrics as score_response
from probe_gros_local_editor_channel import frozen_json, serving
from probe_gros_local_editor_cross import REGIONS, areas_and_weight
from probe_matched_wall_warmth_workbench import target_areas
from probe_mid_matched_wall_cast import box
from probe_multilum_gray_probe import valid
from probe_openstill_look_intake import LUMA, apply_table, read_tables
from probe_reference_warmth_localization import GROS, ROOT as GROS_ROOT
from probe_target_mirror_chroma import STRENGTH, checked_json, checked_rgb, digest, json_to, panel, save
from probe_warmth_development_workbench import (
    Case, Picture, export_cases, read_export, record_routes, research13,
)
from run_positional_warmth_trial import MANIFEST_SHA, read_manifest, read_photo


WALL_RECEIPTS = {
    "mit": ("warm-capture-preflight-bench-v3/mit-1/results.json",
            "1acccdd3a85c4b97fcda327a182a06b607a4cbdea37a97a03eb7e3ea75971751"),
    "beyond_rgb": ("beyond-rgb-near-white-v2/warm-verified-first/results.json",
                   "4811df036d89f4457e7f8d5779c0b2335a7dbdda151b2b882fb7fe8c8c1814ef"),
}
LIGHTS = ("base", "captured")
ROLES = tuple(f"{lamp}-{state}" for lamp in LIGHTS for state in ("off", "on"))
BUDGET = 480


def cohorts(base):
    manifest = read_manifest()
    fixtures = {}
    for family, (receipt_path, expected) in WALL_RECEIPTS.items():
        spec = manifest["families"][family]
        receipt = checked_json(base / receipt_path, expected)
        refs = {role: read_photo(base, spec["reference"][role], family) for role in LIGHTS}
        reference_areas = {"wall_left": box(refs["base"], receipt["boxes"]["wall_left"])}
        entry = spec["target"]["photos"]["off"]
        target = read_photo(base, entry, family)
        areas = target_areas(target, spec["target"], False)
        areas["whole"] = np.ones(target.shape[:2], dtype=bool)
        identities = {role: spec["reference"][role]["png_sha256"] for role in LIGHTS}
        fixtures[family] = (refs, reference_areas, target, areas, dict(identities, target=entry["png_sha256"]))

    portrait_root = base / GROS_ROOT
    portrait = checked_json(portrait_root / "results.json", GROS)["intake"]
    coords = frozen_json(Path(__file__).with_name("gros-local-editor-cross-regions.json"), REGIONS)
    shots = ((2, "cold"), (2, "warm"), (3, "cold"))
    images, hashes = [], []
    for subject, lamp in shots:
        key = str(subject)
        before = portrait[key][lamp]["hashes"]["off"]
        images.append(checked_rgb(portrait_root / key / lamp / "off.png", before))
        hashes.append(before)
    a, b, target = images
    source_areas, _ = areas_and_weight(coords["2"], coords["screen"])
    target_masks, _ = areas_and_weight(coords["3"], coords["screen"])
    if a.shape != b.shape or source_areas["whole"].shape != a.shape[:2] or target_masks["whole"].shape != target.shape[:2]:
        raise ValueError("Changed portrait dimensions")
    portrait_areas = {name: mask for name, mask in source_areas.items() if name != "whole"}
    fixtures["gros"] = (dict(base=a, captured=b), portrait_areas, target, target_masks,
                        dict(zip((*LIGHTS, "target"), hashes, strict=True)))
    return fixtures


def dark_or_clipped_support(frames):
    return np.logical_and.reduce([valid(frame) for frame in frames])


def overlap(base, captured, base_on, captured_on):
    support = dark_or_clipped_support((base, captured, base_on, captured_on))
    coverage = float(support.mean())
    light, edit = [np.subtract(frame[support], base[support], dtype=np.int16)
                   for frame in (captured, base_on)]
    lamp, look = [np.median(delta, axis=0) if len(delta) else np.zeros(3) for delta in (light, edit)]
    lamp_length, look_length = (float(np.linalg.norm(value)) for value in (lamp, look))
    cosine = float(lamp @ look / (lamp_length * look_length)) if lamp_length and look_length else None
    ratio = look_length / lamp_length if lamp_length else None
    checks = dict(coverage=coverage >= .8, lamp_signal=bool(np.max(np.abs(lamp)) >= 4),
                  look_signal=bool(np.max(np.abs(look)) >= 4),
                  warmer=bool(lamp[0] > lamp[2] and look[0] > look[2]),
                  direction=cosine is not None and cosine >= .9,
                  amplitude=ratio is not None and .75 <= ratio <= 1.25)
    return dict(coverage=coverage, samples=int(support.sum()), lamp=lamp.tolist(),
                look=look.tolist(), direction=cosine, ratio=ratio, checks=checks,
                distance=float(np.linalg.norm(lamp - look)), passed=all(checks.values()),
                luma=[float(np.median(delta @ LUMA)) if len(delta) else None for delta in (light, edit)],
                pointwise_mae=float(np.abs(light - edit).mean()) if len(light) else None)


def selection(family, references, areas, tables):
    record = {}
    matches = []
    for zone, location in areas.items():
        base, captured = (references[role][location].reshape(-1, 1, 3) for role in LIGHTS)
        record[zone] = {}
        for name, lut in tables.items():
            if name == "neutral":
                continue
            row = overlap(base, captured, apply_table(base, lut), apply_table(captured, lut))
            record[zone][name] = row
            if row["passed"] and (family != "gros" or zone.startswith("screen_")):
                matches.append((row["distance"], zone, name))
    winner = min(matches) if matches else None
    name = winner[2] if winner else "warmer"
    return name, dict(chosen=name, selection_zone=winner[1] if winner else None, matched_pairs=len(matches), rows=record)


def mae(a, b):
    return float(np.abs(np.subtract(a, b, dtype=np.int16)).mean())


def score(original, expected, frames, areas):
    regions = {}
    for name, area in areas.items():
        lights = {
            lamp: score_response(original, expected, frames[f"{lamp}-off"], frames[f"{lamp}-on"], area)
            for lamp in LIGHTS
        }
        spread = {state: mae(frames[f"base-{state}"][area], frames[f"captured-{state}"][area])
                  for state in ("off", "on")}
        for row in lights.values():
            projection = row["projection"]
            row["projection_required"] = row["original_matches_authored_mae"] > 1.
            row["passed"] = (row["off_matches_original_mae"] <= 3 and row["response_mae"] <= 3
                             and (not row["projection_required"] or
                                  (projection is not None and .75 <= projection <= 1.25)))
        regions[name] = dict(lights=lights, spreads=spread,
                             passed=max(spread.values()) <= 3 and all(row["passed"] for row in lights.values()))
    return regions


def prepare(out, cohorts, tables, deadline):
    cases, admission, photos = {}, {}, {}
    for family, (references, areas, target, _, identities) in cohorts.items():
        folder = out / "inputs" / family
        folder.mkdir(parents=True)
        name, report = selection(family, references, areas, tables)
        if monotonic() > deadline:
            raise TimeoutError("Expired while screening registered reference regions")
        rendered = {}
        for role, image in references.items():
            rendered[f"{role}-off"] = image
            rendered[f"{role}-on"] = apply_table(image, tables[name])
        for zone, location in areas.items():
            actual = overlap(*(rendered[role][location].reshape(-1, 1, 3)
                               for role in ("base-off", "captured-off", "base-on", "captured-on")))
            if actual != report["rows"][zone][name]:
                raise ValueError("ROI and full-frame rendering disagree")
        if not all(np.array_equal(image, apply_table(image, tables["neutral"]))
                   for image in (*references.values(), target)):
            raise ValueError("Neutral LUT changed an input image")
        input_pictures = {}
        for role, rgb in dict(rendered, target=target).items():
            path = folder / f"{role}.png"
            checksum = save(path, rgb)
            if not np.array_equal(read_export(path, checksum, rgb.shape), rgb):
                raise ValueError("Saved RGB8 input pixels changed")
            input_pictures[role] = Picture(path, checksum)
        target_picture = input_pictures.pop("target")
        cases[family] = Case(target_picture, input_pictures, {})
        admission[family] = dict(report, originals=identities,
                                 inputs={role: picture.sha256 for role, picture in input_pictures.items()},
                                 target=target_picture.sha256, neutral_exact=True)
        photos[family] = rendered
        print(f"{family}: {name}, matched ROI/table pairs={report['matched_pairs']}", flush=True)
    return cases, admission, photos


def evaluate(out, cases, cohorts, tables, admission, photos, exports):
    reports = {}
    for family, (_, _, original, areas, _) in cohorts.items():
        folder = out / "analysis" / family
        folder.mkdir(parents=True)
        expected = apply_table(original, tables[admission[family]["chosen"]])
        baseline = {role: read_export(out / "13/cases" / family / f"{role}.png",
                                      exports["outputs"][family][role]["output"], original.shape)
                    for role in ROLES}
        half = {role: np.rint((original.astype(np.float32) + image) / 2).astype(np.uint8)
                for role, image in baseline.items()}
        identity_sha = exports["identities"][cases[family].target.sha256]
        self_image = read_export(out / "13" / f"identity-{cases[family].target.sha256}.png",
                                 identity_sha, original.shape)
        identity = np.array_equal(self_image, original)
        hashes = {role: save(folder / f"half-{role}.png", image) for role, image in half.items()}
        scores = {arm: score(original, expected, frames, areas)
                  for arm, frames in (("13", baseline), ("half", half))}
        board = panel(folder / "comparison.png", {
            "target": {"original": original, "expected edit": expected},
            "reference": photos[family], "13": baseline, "half": half,
        })
        reports[family] = dict(self_exact=bool(identity), self_sha256=identity_sha,
                               target_expected=save(folder / "expected.png", expected), half=hashes,
                               board=board, scores=scores,
                               complete={arm: bool(identity and all(row["passed"] for row in regions.values()))
                                         for arm, regions in scores.items()})
    return reports


def run(base, source, out):
    deadline = monotonic() + BUDGET
    if STRENGTH != .8:
        raise ValueError("80 percent render strength required")
    torch.set_num_threads(4)
    inputs = cohorts(base)
    tables, table_records, _ = read_tables(source)
    out.mkdir()
    cases, admission, photos = prepare(out, inputs, tables, deadline)
    json_to(out / "admission.json", admission)
    folder = out / "13"
    folder.mkdir()
    with serving(research13(folder / "session")) as server:
        exports = export_cases(server, folder, cases)
        record_routes(folder / "session", exports)
    json_to(out / "exports.json", exports)
    rows = evaluate(out, cases, inputs, tables, admission, photos, exports)
    if monotonic() > deadline or not all(row["self_exact"] for row in rows.values()):
        raise RuntimeError("Budget expired or native same-image baseline changed")
    script = Path(__file__)
    json_to(out / "results.json", dict(
        manifest=MANIFEST_SHA, strength=STRENGTH, source_sha256=digest(script),
        protocol_sha256=digest(script.with_name("global-warm-light-look-overlap-protocol.md")),
        table={name: table_records[entry["chosen"]] for name, entry in admission.items()},
        admission_sha256=digest(out / "admission.json"), exports_sha256=digest(out / "exports.json"),
        families=rows, matched_families=[name for name, row in admission.items() if row["matched_pairs"]],
    ))


if __name__ == "__main__":
    parser = ArgumentParser(description=__doc__)
    for parameter in ("base", "source", "out"):
        parser.add_argument(parameter, type=Path)
    args = parser.parse_args()
    began = monotonic()
    run(args.base.absolute(), args.source.absolute(), args.out.absolute())
    print(f"Elapsed: {monotonic() - began:.2f} seconds")
