"""Measure the color-vs-tone response of the normal 13 workbench on fixed charts."""

from argparse import ArgumentParser
from pathlib import Path
from time import monotonic

import numpy as np
from PIL import Image
import torch

from probe_gros_local_editor_channel import serving
from probe_hdm_hdr_equal_luminance import encode, linear_rgb
from probe_openstill_look_intake import apply_table, read_tables
from probe_partial_palette_transport import LIGHTS, ROLES
from probe_portrait_manual_reach import ORIGINAL_EXPORTS, ORIGINAL_RESULTS
from probe_target_mirror_chroma import STRENGTH, checked_json, digest, json_to, panel, save
from probe_warmth_development_workbench import Case, Picture, export_cases, read_export, record_routes, research13


FAMILIES = ("gros", "mit", "beyond_rgb")
LAYOUTS = ("ascending", "descending")
LEVELS = (48, 80, 112, 144, 176, 208)
CELL = 48
HEIGHT = 192
LOOK = "golden-hour"
METRICS = ("mean", "tone_difference", "shape")
BUDGET = 240


def chart(layout):
    levels = LEVELS if layout == LAYOUTS[0] else LEVELS[::-1]
    stripe = np.repeat(np.array(levels, dtype=np.uint8), CELL)
    return np.broadcast_to(stripe[None, :, None], (HEIGHT, len(LEVELS) * CELL, 3)).copy()


def without_linear_trend(values):
    locations = np.asarray(LEVELS, dtype=float) - np.mean(LEVELS)
    centered = np.asarray(values, dtype=float) - np.mean(values)
    return centered - locations * ((locations @ centered) / (locations @ locations))


def measure(rgb, layout, weights=None):
    shape = (HEIGHT, len(LEVELS) * CELL, 3)
    if rgb.shape != shape or rgb.dtype != np.uint8:
        raise ValueError("Expected an original-size RGB8 chart export")
    patches = [rgb[48:144, CELL * index + 16:CELL * index + 32] for index in range(len(LEVELS))]
    if layout == LAYOUTS[1]:
        patches.reverse()
    values, ranges = [], []
    for region in patches:
        ranges.append([int(region.min()), int(region.max())])
        if region.min() < 16 or region.max() > 239:
            values.append(None)
        else:
            linear = linear_rgb(region)
            values.append(float(np.median(np.log(linear[..., 0] / linear[..., 2]))))
    mean = float(np.mean(values)) if None not in values else None
    tilt = float(np.mean(values[3:]) - np.mean(values[:3])) if mean is not None else None
    shape = float(without_linear_trend(values) @ weights) if mean is not None and weights is not None else None
    return dict(level_log_red_blue=values, range_rgb8=ranges, mean=mean, tone_difference=tilt, shape=shape)


def reference_cases(root, manifest, charts):
    cases = {}
    for layout, target in charts.items():
        for family in FAMILIES:
            paths = {role: Picture(root / "source" / family / f"{role}.png",
                                   manifest["outputs"][family][role]["reference"]) for role in ROLES}
            cases[f"{layout}-{family}"] = Case(target, paths, {})
    return cases


def measurements(out, charts, rendered, weights):
    scores, identity = {}, {}
    shape = (HEIGHT, len(LEVELS) * CELL, 3)
    for layout, target in charts.items():
        identity[layout] = rendered["identities"][target.sha256]
        original = read_export(target.path, target.sha256, shape)
        same = read_export(out / "13" / f"identity-{target.sha256}.png", identity[layout], shape)
        np.testing.assert_array_equal(same, original)
        scores[layout] = {}
        for family in FAMILIES:
            group = f"{layout}-{family}"
            folder = out / "13/cases" / group
            outcomes = rendered["outputs"][group]
            rgb = {role: read_export(folder / f"{role}.png", outcomes[role]["output"], shape) for role in ROLES}
            scores[layout][family] = {role: measure(image, layout, weights) for role, image in rgb.items()}
            if layout == LAYOUTS[0]:
                panel(out / f"{family}-charts.png", {
                    "target": {"gray": original},
                    "unedited": {lamp: rgb[f"{lamp}-off"] for lamp in LIGHTS},
                    "warm": {lamp: rgb[f"{lamp}-{LOOK}"] for lamp in LIGHTS},
                })
    return scores, identity


def fit_threshold(rows, family, metric):
    original, edited = [
        [rows[LAYOUTS[0]][other][f"{lamp}-{role}"][metric] for lamp in LIGHTS
         for other in FAMILIES if other != family] for role in ("off", LOOK)
    ]
    if None in original or None in edited:
        return None
    directions = (1,) if metric == "shape" else (1, -1)
    for direction in directions:
        last_off = max(direction * value for value in original)
        first_on = min(direction * value for value in edited)
        if last_off < first_on:
            return dict(direction=direction, boundary=(last_off + first_on) / 2,
                        training_gap=first_on - last_off)
    return None


def fold_scores(rows, family, metric):
    threshold = fit_threshold(rows, family, metric)
    correct, other_triggers, other_unavailable, predictions, values, margins = 0, [], [], {}, {}, {}
    for layout in LAYOUTS:
        predictions[layout] = {}
        values[layout] = {}
        margins[layout] = {}
        for role, read in rows[layout][family].items():
            kind = role.split("-", 1)[1]
            value = read[metric]
            predicted = None
            margin = None
            if threshold is not None and value is not None:
                margin = threshold["direction"] * value - threshold["boundary"]
                predicted = bool(margin > 0)
                if kind in ("off", LOOK):
                    correct += int(predicted == (kind == LOOK))
                elif predicted:
                    other_triggers.append(f"{layout}/{role}")
            elif kind not in ("off", LOOK):
                other_unavailable.append(f"{layout}/{role}")
            predictions[layout][role] = predicted
            margins[layout][role] = margin
            values[layout][role] = value
    def difference(a, b):
        return a - b if a is not None and b is not None else None

    return dict(training=[other for other in FAMILIES if other != family], threshold=threshold,
                correct=correct, count=len(LAYOUTS)*len(LIGHTS)*2,
                other_triggers=other_triggers, other_unavailable=other_unavailable,
                predictions=predictions, margins=margins,
                switches={layout: {lamp: difference(row[f"{lamp}-{LOOK}"], row[f"{lamp}-off"])
                                   for lamp in LIGHTS} for layout, row in values.items()},
                lighting={layout: {kind: difference(row[f"captured-{kind}"], row[f"base-{kind}"])
                                   for kind in ("off", LOOK)} for layout, row in values.items()})


def controls(table):
    original = chart(LAYOUTS[0])
    rendered = apply_table(original, table)
    known = measure(rendered, LAYOUTS[0])
    if known["mean"] is None:
        raise ValueError("The frozen warm control has invalid patches")
    template = without_linear_trend(known["level_log_red_blue"])
    if np.sqrt(np.mean(template**2)) < .02:
        raise ValueError("The frozen warm control has no measurable curve shape")
    weights = template / (template @ template)
    np.testing.assert_allclose(without_linear_trend(np.array(LEVELS)*.001 + .05), 0, atol=1e-12)
    quantized = [measure(encode(linear_rgb(original)*np.array(gain)), LAYOUTS[0], weights)
                 for gain in ((1.25, 1., .8), (.8, 1., 1.25))]
    if any(row["shape"] is None or abs(row["shape"]) > .5 for row in quantized):
        raise ValueError("The curve shape cannot reject the two quantized gain controls")
    positive = measure(rendered, LAYOUTS[0], weights)
    np.testing.assert_allclose(positive["shape"], 1., atol=1e-12)
    return dict(known_warm=positive, shape_rms=float(np.sqrt(np.mean(template**2))),
                quantized_gain=quantized, projection_weights=weights.tolist()), weights


def run(base, pack, out):
    start = monotonic()
    torch.set_num_threads(4)
    if STRENGTH != .8:
        raise ValueError("This experiment uses normal reference strength")
    archive = base / "partial-palette-transport-a"
    manifest = checked_json(archive / "exports.json", ORIGINAL_EXPORTS)
    previous = checked_json(archive / "results.json", ORIGINAL_RESULTS)
    tables, records, _ = read_tables(pack)
    if records[LOOK] != previous["looks"][LOOK]:
        raise ValueError("The frozen warm control changed")
    positive, weights = controls(tables[LOOK])
    out.mkdir()
    json_to(out / "controls.json", positive)
    charts = {}
    for layout in LAYOUTS:
        path = out / f"{layout}.png"
        charts[layout] = Picture(path, save(path, chart(layout)))
    cases = reference_cases(archive, manifest, charts)
    with serving(research13(out / "session")) as server:
        rendered = export_cases(server, out / "13", cases)
        record_routes(out / "session", rendered)
        checkpoint = server.store.engine.checkpoint_sha
    json_to(out / "exports.json", rendered)
    measurements_by_layout, identity = measurements(out, charts, rendered, weights)
    scores = {metric: {family: fold_scores(measurements_by_layout, family, metric) for family in FAMILIES}
              for metric in METRICS}
    totals = {metric: sum(item["correct"] for item in scores[metric].values()) for metric in METRICS}
    passed = totals["shape"] > max(totals["mean"], totals["tone_difference"]) and all(
        row["correct"] == row["count"] for row in scores["shape"].values())
    if monotonic() - start > BUDGET:
        raise TimeoutError("Neutral chart diagnostic exceeded the per-pass budget")
    script = Path(__file__)
    json_to(out / "results.json", dict(protocol=digest(script.with_name("reference-neutral-chart-response-protocol.md")),
                                      script=digest(script), checkpoint=checkpoint, strength=STRENGTH,
                                      controls=positive, identity=identity, export_receipt=digest(out / "exports.json"),
                                      measurement=measurements_by_layout, folds=scores, passed=passed))


if __name__ == "__main__":
    parser = ArgumentParser(description=__doc__)
    for name in ("base", "pack", "out"):
        parser.add_argument(name, type=Path)
    args = parser.parse_args()
    began = monotonic()
    run(args.base, args.pack, args.out)
    print(f"Elapsed: {monotonic() - began:.2f} seconds")
