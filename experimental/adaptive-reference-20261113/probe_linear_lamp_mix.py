"""Construct low-amplitude lighting comparisons from frozen scene-linear captures."""

from argparse import ArgumentParser
import json
from pathlib import Path
import sys

import cv2
import numpy as np
import torch

from background_intervention import target_regions
from probe_fau_two_light_response import encode
from probe_global_warm_light_look_overlap import ROLES, cohorts, mae, score
from probe_gros_local_editor_channel import serving
from probe_mls_light_response import registration
from probe_mls_linear_pilot import read as read_mls
from probe_openstill_look_intake import apply_table, read_tables
from probe_portrait_published_edits import diagnose_alignment
from probe_target_mirror_chroma import checked_rgb, digest, json_to, panel, save
from probe_warmth_development_workbench import Case, Picture, export_cases, read_export, record_routes, research13
from spatial_render import finish_spatial


STOCKS = ("golden-hour", "cooler")
GEOMETRY = Path(__file__).with_name("mit-raw-crossed-opposed-regions.json")
PROTOCOL = Path(__file__).with_name("linear-lamp-mix-protocol.md")
AMOUNT = .25


def mit_inputs(base):
    sys.path.insert(0, str((base / "synclight-real-pixel-input/decoder").resolve()))
    import rawpy

    if rawpy.__version__ != "0.28.0" or rawpy.libraw_version != (0, 22, 2):
        raise ValueError("Frozen RAW decode version changed")
    source = base / "mit-raw-crossed-opposed-source-a"
    receipt = json.loads((source / "sources.json").read_bytes())
    lookup = {entry["key"]: entry for entry in receipt}
    decoded = []
    wb = None
    domains = []
    hashes = []
    for key in ("copyroom-0", "copyroom-4"):
        entry = lookup[key]
        path = source / entry["file"]
        if digest(path) != entry["sha256"]:
            raise ValueError("A fixed MIT RAW changed")
        hashes.append(entry["sha256"])
        with rawpy.imread(str(path)) as raw:
            domains.append((raw.white_level, tuple(raw.black_level_per_channel)))
            if wb is None:
                wb = list(raw.camera_whitebalance)
            image = raw.postprocess(demosaic_algorithm=rawpy.DemosaicAlgorithm.LINEAR,
                                    use_camera_wb=False, use_auto_wb=False, user_wb=wb,
                                    output_color=rawpy.ColorSpace.sRGB, gamma=(1, 1),
                                    no_auto_bright=True, bright=1/16, output_bps=16, half_size=True)
        if image.dtype != np.uint16 or abs(image.shape[1]/image.shape[0]-1024/683) > .02:
            raise ValueError("Raw decode geometry or precision changed")
        values = cv2.resize(image.astype(np.float64), (1024, 683), interpolation=cv2.INTER_AREA)
        decoded.append(values*16)
    if domains[0] != domains[1]:
        raise ValueError("The two RAW files disagree on camera code range")
    return tuple(decoded), {"raw_sha256": hashes, "fixed_wb": wb, "camera_domain": domains[0]}


def mls_inputs(base, key):
    source = base / "mls-linear-pilot-inputs"
    witness = json.loads((source / "intake.json").read_bytes())["entries"]
    names = [f"{key}_{name}.png" for name in ("2HAL_DESK", "2HAL_DESK_LED-B025")]
    result = tuple(read_mls(source / name, witness[name]).astype(np.float64)*4 for name in names)
    return result, {"raw_sha256": [witness[name]["sha256"] for name in names]}


def reference_regions(scene, rgb):
    if scene != "copyroom":
        return {"neutral_proxy": target_regions(rgb, np.zeros(rgb.shape[:2], bool))["neutral_proxy"]}
    boxes = json.loads(GEOMETRY.read_bytes())["copyroom"]
    regions = {}
    for name, rectangles in boxes.items():
        mask = np.zeros(rgb.shape[:2], bool)
        for x0, y0, x1, y1 in rectangles:
            mask[y0:y1, x0:x1] = True
        regions[name] = mask
    return regions


def matched(before, changed, edit, mixed_edit, area, linear_good):
    complete = area & linear_good
    for frame in (before, changed, edit, mixed_edit):
        complete &= ((frame >= 4) & (frame <= 251)).all(axis=2)
    count = int(complete.sum())
    coverage = count/max(int(area.sum()), 1)
    if not count:
        return {"coverage": coverage, "pixels": count, "passed": False}
    baseline = before[complete].astype(np.float64)
    lamp, look = [np.median(frame[complete] - baseline, axis=0) for frame in (changed, edit)]
    lamp_size, look_size = np.linalg.norm(lamp), np.linalg.norm(look)
    direction = float(lamp@look/(lamp_size*look_size)) if lamp_size and look_size else None
    ratio = float(look_size/lamp_size) if lamp_size else None
    checks = dict(coverage=coverage >= .8 and count >= 256,
                  amplitude=ratio is not None and .75 <= ratio <= 1.25,
                  direction=direction is not None and direction >= .90,
                  signal=bool(min(np.abs(lamp).mean(), np.abs(look).mean()) >= 3))
    return {"coverage": coverage, "pixels": count, "lamp": lamp.tolist(), "look": look.tolist(),
            "direction": direction, "ratio": ratio, "checks": checks, "passed": all(checks.values())}


def picture(path, pixels):
    return Picture(path, save(path, pixels))


def prepare(base, out, tables, reverse):
    scenes = ("copyroom", "02", "03")
    results, passed, photos = {}, [], {}
    for scene in reversed(scenes) if reverse else scenes:
        inputs, identity = mit_inputs(base) if scene == "copyroom" else mls_inputs(base, scene)
        first, second = inputs
        live = tuple(encode(a.clip(0, 65535)) for a in inputs)
        geometry = diagnose_alignment(*live)
        minimum = .90 if scene == "copyroom" else .50
        legacy_correlation = geometry["gradient_cosine"] if scene == "copyroom" else registration(*live)
        aligned = legacy_correlation >= minimum and max(map(abs, geometry["shift"])) <= 1
        key = "mit" if scene == "copyroom" else "mls"
        linear_good = ((first > 0) & (first < 65535) & (second > 0) & (second < 65535)).all(axis=2)
        results[scene] = {"source": key, "identity": identity, "geometry": geometry,
                          "source_alignment_score": legacy_correlation,
                          "alignment_passed": aligned, "cases": {}}
        for n in (1, 0) if reverse else (0, 1):
            original = live[n]
            mixed = encode(((1-AMOUNT)*inputs[n] + AMOUNT*inputs[1-n]).clip(0, 65535))
            masks = reference_regions(scene, original)
            for name in reversed(STOCKS) if reverse else STOCKS:
                label = f"{scene}-{n}-{name}"
                base_on, captured_on = (apply_table(image, tables[name]) for image in (original, mixed))
                colors = dict(zip(ROLES, (original, base_on, mixed, captured_on), strict=True))
                stats = {area: matched(original, mixed, base_on, captured_on, mask, linear_good)
                         for area, mask in masks.items()}
                if aligned and any(row["passed"] for row in stats.values()):
                    passed.append((key, scene, n, name, label))
                directory = out / "source" / label
                directory.mkdir(parents=True)
                photos[label] = {role: picture(directory / f"{role}.png", rgb) for role, rgb in colors.items()}
                results[scene]["cases"][label] = {"regions": stats,
                                                   "files": {role: p.sha256 for role, p in photos[label].items()}}
    first_by_source = {}
    for record in sorted(passed, key=lambda row: (row[0], row[1], row[2], STOCKS.index(row[3]))):
        first_by_source.setdefault(record[0], record)
    return results, photos, first_by_source, len(passed)


def compare(base, out, photos, selected, tables):
    if not selected:
        return {}, None
    targets = cohorts(base)
    cases, original = {}, {}
    directory = out / "target-inputs"
    directory.mkdir()
    for family in ("mit", "gros"):
        _, _, rgb, masks, _ = targets[family]
        original[family] = rgb, masks
        shot = picture(directory / f"{family}.png", rgb)
        for _, (_, _, _, name, label) in selected.items():
            cases[f"{family}/{label}"] = Case(shot, photos[label], {})
    normal = out / "normal"
    with serving(research13(normal)) as server:
        receipt = export_cases(server, normal, cases)
    record_routes(normal, receipt)
    json_to(out / "exports.json", receipt)
    results = {}
    for path, case in cases.items():
        family, label = path.split("/")
        source = next(record for record in selected.values() if record[-1] == label)
        rgb, masks = original[family]
        identity = receipt["identities"][case.target.sha256]
        same = read_export(normal / f"identity-{case.target.sha256}.png", identity, rgb.shape)
        np.testing.assert_array_equal(rgb, same)
        expected = apply_table(rgb, tables[source[3]])
        archived = {role: read_export(normal / "cases" / path / f"{role}.png", row["output"], rgb.shape)
                    for role, row in receipt["outputs"][path].items()}
        half = {role: finish_spatial(rgb, frame, .5) for role, frame in archived.items()}
        folder = out / "compare" / path
        folder.mkdir(parents=True)
        save(folder / "expected.png", expected)
        for role, frame in half.items():
            save(folder / f"half-{role}.png", frame)
        rows = {name: score(rgb, expected, images, masks) for name, images in (("13", archived), ("half", half))}
        for name, row in rows.items():
            for zone in masks:
                row[zone]["expected_mae"] = mae(rgb[masks[zone]], expected[masks[zone]])
                row[zone]["absolute_mae"] = {
                    role: mae((archived if name == "13" else half)[role][masks[zone]], expected[masks[zone]])
                    for role in ("base-on", "captured-on")}
        board = panel(folder / "compare.png", {
            "reference": {role: checked_rgb(item.path, item.sha256) for role, item in photos[label].items()},
            "13 outputs": {**archived, "expected on": expected},
            "half outputs": {**half, "target": rgb},
        })
        results[path] = {"scores": rows, "panel_sha256": board,
                         "full_passes": {arm: all(zone["passed"] and max(zone["absolute_mae"].values()) <= 3
                                                    for zone in values.values()) for arm, values in rows.items()}}
    return results, digest(out / "exports.json")


def run(base, out, reverse):
    torch.set_num_threads(2)
    out.mkdir()
    tables, identities, _ = read_tables(base / "openstill-look-intake-source")
    admission, photos, selected, eligible = prepare(base, out, tables, reverse)
    results, exports = compare(base, out, photos, selected, tables)
    json_to(out / "results.json", {"admission": admission, "amount": AMOUNT,
                                  "matched_directions": eligible, "selected": selected,
                                  "results": results, "exports_sha256": exports,
                                  "table_identity": {name: identities[name] for name in STOCKS},
                                  "protocol_sha256": digest(PROTOCOL)})
    print(f"{eligible} matched directions, {len(results)} compared targets", flush=True)


if __name__ == "__main__":
    parser = ArgumentParser(description=__doc__)
    parser.add_argument("base", type=Path)
    parser.add_argument("out", type=Path)
    parser.add_argument("--reverse", action="store_true")
    run(**vars(parser.parse_args()))
