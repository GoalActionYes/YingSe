"""Test whether non-collinear shading predicts a fixed warm look in ordinary RGB pairs."""
from argparse import ArgumentParser
from pathlib import Path
from time import monotonic

import cv2
import numpy as np
from PIL import Image
import torch

from probe_global_warm_light_look_overlap import LIGHTS, ROLES, cohorts, score
from probe_gros_local_editor_channel import serving
from probe_openstill_look_intake import LUMA, apply_table, read_tables
from probe_physical_blue_global_fit import linear
from probe_target_mirror_chroma import digest, json_to, panel, save
from probe_warmth_development_workbench import (
    Case, Picture, export_cases, read_export, record_routes, research13,
)


FORMATS = ("png", "jpeg")
LOOK = "golden-hour"
MATCHED = {"mit": "gros", "gros": "mit"}
BUDGET_SECONDS = 300
MARGINS = (0.002, 0.001)


def perpendicular_fraction(first, middle, last):
    chord = last - first
    distance = np.linalg.norm(chord, axis=-1)
    return np.linalg.norm(np.cross(chord, middle-first), axis=-1) / distance**2


def geometry_controls():
    base = np.array([.12, .21, .32])
    direction = np.array([.04, .08, .03])
    a, b, c = [base + k*direction for k in (.1, .5, .9)]
    mixture = float(perpendicular_fraction(a, b, c))
    scalar = float(perpendicular_fraction(.3*base, .6*base, .9*base))
    normal = np.cross(direction, [1, 0, 0])
    displacement = .02*normal/np.linalg.norm(normal)
    displaced = float(perpendicular_fraction(a, b+displacement, c))
    expected = .02/np.linalg.norm(c-a)
    if max(mixture, scalar) >= 1e-12 or not np.isclose(displaced, expected, rtol=0, atol=1e-12):
        raise ValueError("Geometric control failed")
    return dict(two_lights=mixture, gain=scalar, displaced=displaced, expected=expected)


def blocks(image):
    height, width = image.shape[:2]
    scale = 512 / max(height, width)
    size = (round(width*scale), round(height*scale))
    linear_rgb = cv2.resize(linear(image), size, interpolation=cv2.INTER_AREA)
    support = cv2.resize(
        ((image >= 16) & (image <= 239)).all(axis=-1).astype(np.float32), size,
        interpolation=cv2.INTER_AREA,
    )
    rows, cols = size[1]//8, size[0]//8
    rgb = linear_rgb[:8*rows, :8*cols].reshape(rows, 8, cols, 8, 3)
    support = support[:8*rows, :8*cols].reshape(rows, 8, cols, 8)
    return rgb.mean(axis=(1, 3)), (rgb @ LUMA).std(axis=(1, 3)), support.mean(axis=(1, 3)) >= .9


def trajectory_rows(rgb, deviation, support):
    left, mid, right = rgb[:, :-2], rgb[:, 1:-1], rgb[:, 2:]
    luminance = rgb @ LUMA
    before, center, after = luminance[:, :-2], luminance[:, 1:-1], luminance[:, 2:]
    endpoint = np.abs(after-before)
    minimum_luma = np.minimum(before, after)
    ratio = np.divide(center-before, after-before, out=np.zeros_like(before), where=endpoint > 0)
    valid = ((endpoint >= .06) & (endpoint >= .20*minimum_luma) & (ratio >= .2) & (ratio <= .8)
             & support[:, :-2] & support[:, 1:-1] & support[:, 2:])
    for values in (deviation[:, :-2], deviation[:, 1:-1], deviation[:, 2:]):
        valid &= values <= .25*endpoint
    return perpendicular_fraction(left[valid], mid[valid], right[valid])


def descriptor(image):
    rgb, deviation, support = blocks(image)
    horizontal = trajectory_rows(rgb, deviation, support)
    vertical = trajectory_rows(rgb.transpose(1, 0, 2), deviation.T, support.T)
    traces = np.concatenate((horizontal, vertical))
    return dict(horizontal=len(horizontal), vertical=len(vertical),
                bend=float(np.median(traces)) if len(traces) >= 64 else None)


def pair_readout(target_stats, reference):
    stats = descriptor(reference)
    a, b = target_stats["bend"], stats["bend"]
    return dict(stats, number=None if a is None or b is None else b-a)


def threshold(development):
    scores = {role: row["number"] for role, row in development.items()}
    if any(value is None for value in scores.values()):
        return dict(value=None, reason="missing_trajectories")
    off = max(scores[f"{lamp}-off"] for lamp in LIGHTS)
    on = min(scores[f"{lamp}-on"] for lamp in LIGHTS)
    if off + MARGINS[0] >= on:
        return dict(value=None, reason="overlap_or_small_gap", off_max=off, on_min=on)
    return dict(value=(off + on)/2, reason=None, off_max=off, on_min=on)


def direction(scores, receipt):
    decision = {}
    limit = receipt["value"]
    for role, row in scores.items():
        value = row["number"]
        gap = float(value-limit) if value is not None and limit is not None else None
        if gap is None or abs(gap) < MARGINS[1]:
            verdict = None
        else:
            verdict = "on" if gap > 0 else "off"
        decision[role] = dict(state=verdict, matches=bool(verdict == role.split("-")[1]), gap=gap)
    return decision


def prepare(out, fixtures, lut):
    cases, readouts, prepared = {}, {}, {}
    for family, (refs, _, target, _, hashes) in fixtures.items():
        input_folder = out / "inputs" / family
        input_folder.mkdir(parents=True)
        target_path = input_folder / "target.png"
        picture = Picture(target_path, save(target_path, target))
        target_stats = descriptor(target)
        readouts[family] = dict(target=dict(target_stats, input=picture.sha256), original=hashes)
        for encoding in FORMATS:
            name = f"{family}/{encoding}"
            folder = input_folder / encoding
            folder.mkdir()
            views, photos, stats = {}, {}, {}
            for role in ROLES:
                lamp, state = role.split("-")
                rgb = refs[lamp] if state == "off" else apply_table(refs[lamp], lut)
                path = folder / f"{role}.{encoding}"
                if encoding == "png":
                    save(path, rgb)
                else:
                    Image.fromarray(rgb).save(path, quality=85, subsampling=2)
                with Image.open(path) as image:
                    view = np.array(image.convert("RGB"))
                views[role] = view
                photos[role] = Picture(path, digest(path))
                stats[role] = dict(pair_readout(target_stats, view), input=photos[role].sha256)
            cases[name] = Case(picture, photos, {})
            prepared[name] = views
            readouts[family][encoding] = stats
    return cases, readouts, prepared


def verdicts(readouts):
    values = {family: threshold(readouts[family]["png"]) for family in MATCHED}
    individual = {}
    for family in readouts:
        sources = (MATCHED[family],) if family in MATCHED else tuple(MATCHED)
        individual[family] = {encoding: {
            src: direction(readouts[family][encoding], values[src]) for src in sources
        } for encoding in FORMATS}
    return dict(calibration=values, individual=individual,
                passed=all(row["matches"] for family in MATCHED
                           for states in individual[family].values()
                           for path in states.values() for row in path.values()))


def measure(original, expected, images, regions):
    readings = score(original, expected, images, regions)
    passed = all(region["passed"] and all(
        row["on_matches_authored_mae"] <= 3 for row in region["lights"].values()
    ) for region in readings.values())
    return dict(regions=readings, exact_gate=passed)


def evaluate(out, fixtures, prepared, lut, classifications, exports):
    reports = {}
    for family, (_, _, original, regions, _) in fixtures.items():
        truth = apply_table(original, lut)
        reports[family] = {}
        for encoding in FORMATS:
            name = f"{family}/{encoding}"
            folder = out / "comparisons" / name
            folder.mkdir(parents=True)
            readback = exports["outputs"][name]
            baseline = {role: read_export(out / "13/cases" / name / f"{role}.png",
                                          readback[role]["output"], original.shape) for role in ROLES}
            identity_key = exports["targets"][name]
            identity = read_export(out / "13" / f"identity-{identity_key}.png",
                                   exports["identities"][identity_key], original.shape)
            if not np.array_equal(identity, original):
                raise ValueError("Baseline changed identical input")
            channels = {"13": baseline}
            diagnostics = {}
            for src, path in classifications["individual"][family][encoding].items():
                candidate = {}
                for role in ROLES:
                    state = path[role]["state"]
                    candidate[role] = baseline[role] if state is None else truth if state == "on" else original
                channels[src] = candidate
                scores = measure(original, truth, candidate, regions)
                diagnostics[src] = dict(scores, output={
                    role: save(folder / f"{src}-{role}.png", image) for role, image in candidate.items()
                }, unchanged={role: bool(np.array_equal(image, baseline[role])) for role, image in candidate.items()})
            preview = panel(folder / "comparison.png", {
                "target": {"original": original, "expected warm": truth},
                "reference": prepared[name],
                **channels,
            })
            reports[family][encoding] = dict(
                reference=readback, expected=save(folder / "expected.png", truth), baseline=measure(original, truth, baseline, regions),
                diagnostic=diagnostics, same_image=True, board=preview,
            )
    return reports


def run(base, source, out):
    began = monotonic()
    torch.set_num_threads(4)
    cv2.setNumThreads(1)
    fixtures = cohorts(base)
    tables, records, _ = read_tables(source)
    lut = tables[LOOK]
    out.mkdir()
    control = geometry_controls()
    cases, inputs, prepared = prepare(out, fixtures, lut)
    json_to(out / "inputs.json", inputs)
    decision = verdicts(inputs)
    json_to(out / "readout.json", decision)
    print(decision["calibration"], flush=True)
    folder = out / "13"
    folder.mkdir()
    with serving(research13(folder / "session")) as server:
        exports = export_cases(server, folder, cases)
        record_routes(folder / "session", exports)
    json_to(out / "exports.json", exports)
    reports = evaluate(out, fixtures, prepared, lut, decision, exports)
    elapsed = monotonic()-began
    if elapsed > BUDGET_SECONDS:
        raise TimeoutError("Shading test exceeded frozen machine budget")
    script = Path(__file__)
    json_to(out / "results.json", dict(
        look=LOOK, look_id=records[LOOK], geometry=control, score=decision, cases=reports,
        receipts={name: digest(out / f"{name}.json") for name in ("inputs", "readout", "exports")},
        script_sha256=digest(script), protocol_sha256=digest(script.with_name("shared-warm-look-shading-bend-protocol.md")),
    ))
    print(f"Elapsed: {elapsed:.2f} seconds")


if __name__ == "__main__":
    parser = ArgumentParser(description=__doc__)
    for name in ("base", "source", "out"):
        parser.add_argument(name, type=Path)
    options = parser.parse_args()
    run(options.base.absolute(), options.source.absolute(), options.out.absolute())
