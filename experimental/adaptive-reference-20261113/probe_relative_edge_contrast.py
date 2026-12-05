"""Screen ordinary-input contrast transfer using log-luminance differences within matching-color edges."""

from argparse import ArgumentParser
import json
from pathlib import Path
from time import monotonic

import numpy as np
import torch

from probe_darktable_info_balance import output_metrics
from probe_equalizer_hue_replay import regions_for
from probe_equalizer_reference_identifiability import load_archive
from probe_luma_chroma_decouple import LUMA, combine_linear, encoded, linear
from probe_shared_chromaticity_luma import PRESSURE_FOLDER, PRESSURE_SHA, exposure
from probe_target_mirror_chroma import checked_json, checked_rgb, digest, panel, save
from probe_warmth_development_workbench import CHECKPOINT, STRENGTH
from spatial_render import SpatialEngine, finish_spatial


PROTOCOL = Path(__file__).with_name("relative-edge-contrast-protocol.md")
METHODS = ("13", "keep-luma", "edge")
OFFSETS = (4, 16)
PERCENTILES = (.55, .75, .90)
MIN_VALUE = .01
PIXELS = 128
EXPOSURES = (("copyroom-0", "living-0"), ("living-0", "home"), ("home", "first"))
CONTRAST = (("copyroom-4", "living-0"), ("living-4", "copyroom-0"), ("home", "first"))
AUTHORED = (("first", "second", "snow"), ("second", "first", "grass"),
            ("home", "first", "grass"), ("home", "second", "snow"))
CAPTURE = (("copyroom-4", "living-0", "living-4"), ("living-4", "copyroom-0", "copyroom-4"))
GAINS = {"soft": .72, "hard": 1.32}
STOPS = {"bright": .5, "dark": -.5}


def edge_summary(rgb):
    light = rgb @ LUMA
    logs = np.log(np.maximum(light, 1e-6))
    normalized = np.divide(rgb, rgb.sum(axis=2, keepdims=True), out=np.zeros_like(rgb),
                           where=rgb.sum(axis=2, keepdims=True) > 0)
    valid = (light >= .02) & (light <= .75)
    results = {}
    for offset in OFFSETS:
        for axis in (0, 1):
            a = (slice(None, -offset), slice(None)) if axis == 0 else (slice(None), slice(None, -offset))
            b = (slice(offset, None), slice(None)) if axis == 0 else (slice(None), slice(offset, None))
            near = (np.abs(normalized[a] - normalized[b]).sum(axis=2) <= .06) & valid[a] & valid[b]
            log_a, log_b = logs[a][near], logs[b][near]
            center = (log_a + log_b) * .5
            if len(center):
                lower, upper = np.quantile(center, [.25, .75])
                mid = (center >= lower) & (center <= upper)
                differences = np.abs(log_b - log_a)[mid]
            else:
                differences = np.empty((0,))
            values = np.quantile(differences, PERCENTILES).tolist() if len(differences) >= PIXELS else None
            results[f"{offset}-{axis}"] = {"samples": len(differences), "values": values}
    return results


def infer_contrast(target, reference):
    ratios = []
    for key, row in target.items():
        first, second = row["values"], reference[key]["values"]
        if first is not None and second is not None:
            ratios.extend(other / value for value, other in zip(first, second, strict=True)
                          if min(value, other) > MIN_VALUE)
    if len(ratios) < 6:
        return None, len(ratios)
    return float(np.clip(np.median(ratios), .65, 1.55)), len(ratios)


def tone_guide(original, power):
    light = linear(original) @ LUMA
    pivot = max(float(np.median(light)), .01)
    mapped = pivot * (light / pivot) ** power
    return np.repeat(np.rint(encoded(mapped)).astype(np.uint8)[..., None], 3, axis=2)


def command_contrast(original, power):
    pixels, _ = combine_linear(tone_guide(original, power), linear(original))
    return pixels


def renderer(engine, cache):
    def features(img):
        key = (img.shape, img.tobytes())
        if key not in cache:
            thumb = engine.analysis(img)[0].permute(1, 2, 0).cpu().numpy()
            cache[key] = edge_summary(linear(thumb.astype(float) * 255))
        return cache[key]

    @torch.inference_mode()
    def run_pair(target, reference):
        if np.array_equal(target, reference):
            return dict.fromkeys(METHODS, target.copy()), {"route": "identity"}
        normal = finish_spatial(target, engine.prepare(target, reference).apply(target), STRENGTH)
        anchor = tone_guide(target, 1.)
        neutral, diagnostic = combine_linear(anchor, linear(normal))
        first, second = features(target), features(reference)
        power, count = infer_contrast(first, second)
        output = normal
        report = {"route": "fallback" if power is None else "contrast", "power": power, "paired_values": count,
                  "statistics": {"target": first, "reference": second}, "keep-luma": diagnostic}
        if power is not None:
            guide = finish_spatial(anchor, tone_guide(target, power), STRENGTH)
            output, report["edge"] = combine_linear(guide, linear(normal))
        return {"13": normal, "keep-luma": neutral, "edge": output}, report

    return run_pair


def planned_cases(states):
    for target, reference in CONTRAST:
        base = states[reference]["off"]
        for label, power in GAINS.items():
            yield f"{target}-from-{reference}-{label}", target, label, base, command_contrast(base, power)
    for target, reference in EXPOSURES:
        base = states[reference]["off"]
        for label, stop in STOPS.items():
            yield f"{target}-from-{reference}-{label}", target, label, base, exposure(base, stop)
    for target, first, second in CAPTURE:
        yield f"{target}-from-{first}-capture", target, "capture", states[first]["off"], states[second]["off"]
    for target, reference, label in AUTHORED:
        yield f"{target}-from-{reference}-{label}", target, label, states[reference]["off"], states[reference][label]


def compare_y(before, after, original, expected):
    response = (after.astype(np.int32) - before) @ LUMA
    wanted = (expected.astype(np.int32) - original) @ LUMA
    norm = float(np.square(wanted).sum())
    return {"prediction_mae": float(np.abs((after.astype(np.int32) - expected) @ LUMA).mean()),
            "mae": float(np.abs(response - wanted).mean()),
            "projection": float((response * wanted).sum() / norm) if norm > 1e-6 else None}


def run(base, out, reverse):
    start = monotonic()
    states, _ = load_archive(base)
    out.mkdir()
    torch.set_num_threads(4)
    engine = SpatialEngine("multiref-v1")
    if engine.checkpoint_sha != CHECKPOINT:
        raise ValueError("Wrong baseline checkpoint")
    predict = renderer(engine, {})
    cases, boards = {}, {}
    order = sorted(planned_cases(states), key=lambda item: item[0], reverse=reverse)
    for key, target, label, off, on in order:
        original = states[target]["off"]
        same, _ = predict(original, original)
        for frame in same.values():
            np.testing.assert_array_equal(frame, original)
        artifacts, routes = {}, {}
        for phase, pixels in (("off", off), ("on", on)):
            images, routes[phase] = predict(original, pixels)
            artifacts[phase] = {method: save(out / f"{key}-{phase}-{method}.png", frame)
                                for method, frame in images.items()}
        cases[key] = {"target": target, "label": label, "artifacts": artifacts, "routes": routes}

    fixed = base / PRESSURE_FOLDER
    prior = checked_json(fixed / "results.json", PRESSURE_SHA)["scores"]["bounded"]
    ref = checked_rgb(fixed / "bounded-common-reference.png", prior["outputs"]["common-reference"]["reference"])
    target = states[prior["target"]]["off"]
    pressure, routing = predict(target, ref)
    original_pressure = checked_rgb(fixed / "13" / "cases" / "bounded" / "common-reference.png",
                                    prior["outputs"]["common-reference"]["output"])
    np.testing.assert_array_equal(pressure["13"], original_pressure)
    pressure_artifacts = {method: save(out / f"pressure-{method}.png", pixels)
                         for method, pixels in pressure.items()}
    boards["pressure"] = {"target": target, **pressure}

    for key, target_name, label, _, _ in order:
        row = cases[key]
        original = states[target_name]["off"]
        if label in GAINS:
            edited = command_contrast(original, GAINS[label])
        elif label in STOPS:
            edited = exposure(original, STOPS[label])
        elif label == "capture":
            edited = original
        else:
            edited = states[target_name][label]
        expected = finish_spatial(original, edited, STRENGTH)
        areas = regions_for(target_name, original, expected)
        for method in METHODS:
            off, on = [checked_rgb(out / f"{key}-{phase}-{method}.png", row["artifacts"][phase][method])
                       for phase in ("off", "on")]
            row.setdefault("scores", {})[method] = output_metrics(original, expected, {"off": off, "on": on}, areas)
            row.setdefault("luma", {})[method] = compare_y(off, on, original, expected)
            boards.setdefault(key, {"target": original, "expected": expected})[method] = on
    errors = {method: float(np.abs(np.subtract(frame, target, dtype=np.int16)).mean()) for method, frame in pressure.items()}
    evidence = {"protocol": digest(PROTOCOL), "script": digest(Path(__file__)), "checkpoint": CHECKPOINT,
                "pressure": {"artifacts": pressure_artifacts, "route": routing, "errors": errors},
                "cases": cases, "board": panel(out / "compare.png", dict(sorted(boards.items())))}
    (out / "results.json").write_text(json.dumps(evidence, sort_keys=True, indent=2, allow_nan=False) + "\n",
                                     encoding="utf-8")
    duration = monotonic() - start
    print("Pressure:", errors, routing["route"], routing.get("power"), flush=True)
    for label in ("soft", "hard", "bright", "dark"):
        rows = [record for record in cases.values() if record["label"] == label]
        print(label, {method: [round(row["luma"][method]["projection"] or 0, 3) for row in rows]
                      for method in METHODS}, flush=True)
    print(f"Completed in {duration:.2f}s", flush=True)
    if duration > 240:
        raise TimeoutError("Outside fixed development budget")


if __name__ == "__main__":
    parser = ArgumentParser(description=__doc__)
    parser.add_argument("base", type=Path)
    parser.add_argument("out", type=Path)
    parser.add_argument("--reverse", action="store_true")
    run(**vars(parser.parse_args()))
