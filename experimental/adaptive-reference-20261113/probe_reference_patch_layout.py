"""Test a brightness-conditioned spatial colour statistic against four-state development pairs."""

from argparse import ArgumentParser
from hashlib import sha256
import json
from pathlib import Path
from time import monotonic

import numpy as np

from probe_global_warm_light_look_overlap import LIGHTS, ROLES, cohorts
from probe_openstill_look_intake import LUMA, apply_table, read_tables
from probe_shared_warm_look_shading_bend import FORMATS, MATCHED, blocks, measure
from probe_target_mirror_chroma import checked_json, checked_rgb, digest, panel, save
from probe_vision_warmth_intent import EXPORTS, INPUTS


PROTOCOL = Path(__file__).with_name("reference-patch-layout-protocol.md")
KINGSTON = "kingston_dining10-08-00-golden-hour"
KINGSTON_EXPORTS = "665d0790fd236eab17e1f1e4b2b184ad433f755f424de97122c81bd2cd6335c4"
BUDGET_SECONDS = 180


def squared_difference(values, left, right):
    return float(np.square(values[left] - values[right]).mean())


def spatial_score(luma, chroma, valid):
    grid = np.arange(valid.size).reshape(valid.shape)
    lag = 4
    starts = np.concatenate((grid[:, :-lag].ravel(), grid[:-lag].ravel()))
    ends = np.concatenate((grid[:, lag:].ravel(), grid[lag:].ravel()))
    usable = valid.ravel()
    keep = usable[starts] & usable[ends]
    starts, ends = starts[keep], ends[keep]
    result = dict(pairs=len(starts), blocks=int(usable.sum()), value=None)
    if len(starts) < 64:
        return result

    brightness = np.floor(luma.ravel() / .05).astype(int)
    indices = tuple(np.flatnonzero(usable & (brightness == level))
                    for level in np.unique(brightness[usable]))
    values = chroma.reshape(-1, 2)
    observed = squared_difference(values, starts, ends)
    random = np.random.default_rng(13)
    scrambled = values.copy()
    shuffled_energy = []
    for _ in range(16):
        for indices_in_bin in indices:
            scrambled[indices_in_bin] = values[random.permutation(indices_in_bin)]
        shuffled_energy.append(squared_difference(scrambled, starts, ends))
    reference = float(np.mean(shuffled_energy))
    value = 1 - observed / reference if reference > 1e-8 else None
    return dict(result, value=value, observed=observed, shuffled=reference)


def descriptor(image):
    rgb, deviation, support = blocks(image)
    support &= deviation <= .015
    safe = np.maximum(rgb, np.finfo(rgb.dtype).tiny)
    chroma = np.log(safe[:, :, (0, 2)] / safe[:, :, 1:2])
    return spatial_score(rgb @ LUMA, chroma, support)


def fit(records):
    values = {role: records[role]["value"] for role in ROLES}
    if any(value is None for value in values.values()):
        return dict(threshold=None, reason="missing_support")
    off = [values[f"{lamp}-off"] for lamp in LIGHTS]
    on = [values[f"{lamp}-on"] for lamp in LIGHTS]
    high_gap, low_gap = min(on)-max(off), min(off)-max(on)
    if high_gap >= .02:
        return dict(threshold=(min(on)+max(off))/2, sign=1, gap=high_gap)
    if low_gap >= .02:
        return dict(threshold=(min(off)+max(on))/2, sign=-1, gap=low_gap)
    return dict(threshold=None, reason="overlap_or_small_gap", gaps=[high_gap, low_gap])


def choose(value, calibration):
    threshold = calibration["threshold"]
    if value is None or threshold is None or abs(value - threshold) < .01:
        return "fallback"
    return "on" if (value - threshold) * calibration["sign"] > 0 else "off"


def render(target, reference, action, original_output, lut):
    if action == "off" or np.array_equal(target, reference):
        return target.copy()
    if action == "on":
        return apply_table(target, lut)
    return original_output


def controls():
    yy, xx = np.indices((32, 32))
    values = np.stack((xx / 32, yy / 32), axis=-1)
    flat = np.full(yy.shape, .3)
    support = np.ones(yy.shape, dtype=bool)
    coherent = spatial_score(flat, values, support)
    scrambled = np.random.default_rng(97).permutation(values.reshape(-1, 2)).reshape(values.shape)
    shuffled = spatial_score(flat, scrambled, support)
    const = spatial_score(flat, np.zeros_like(values), support)
    assert coherent["value"] > .8 and abs(shuffled["value"]) < .1 and const["value"] is None
    assert abs(spatial_score(flat, values + 1, support)["value"] - coherent["value"]) < 1e-12
    sample = np.full((8, 8, 3), 127, dtype=np.uint8)
    assert np.array_equal(render(sample, sample, "on", None, None), sample)
    return dict(coherent=coherent, scrambled=shuffled, constant=const, same_image=True)


def pressure_check(baseline, candidate):
    details = {}
    for area, old in baseline["regions"].items():
        for lamp, prior in old["lights"].items():
            now = candidate["regions"][area]["lights"][lamp]
            keep = now["off_matches_original_mae"] - prior["off_matches_original_mae"] <= 1
            prior_style = (prior["response_mae"] <= 3 and prior["on_matches_authored_mae"] <= 3
                           and (not prior["projection_required"]
                                or prior["projection"] is not None and .75 <= prior["projection"] <= 1.25))
            current_style = (now["response_mae"] <= 3 and now["on_matches_authored_mae"] <= 3
                             and (not now["projection_required"]
                                  or now["projection"] is not None and .75 <= now["projection"] <= 1.25))
            details[f"{area}/{lamp}"] = keep and (not prior_style or current_style)
    return details


def evaluate(name, out, paths, records, routes, target, regions, lut):
    folder = out / name
    folder.mkdir(parents=True)
    frames, old, new, identities = {}, {}, {}, {}
    for role in ROLES:
        ref_path, frame_path = paths(role)
        pinned = records[role]
        frames[role] = checked_rgb(ref_path, pinned["reference"])
        old[role] = checked_rgb(frame_path, pinned["output"])
        new[role] = render(target, frames[role], routes[role], old[role], lut)
        identities[role] = dict(reference=pinned["reference"], previous=pinned["output"],
                                candidate=save(folder / f"{role}.png", new[role]),
                                unchanged=bool(np.array_equal(old[role], new[role])))
    expected = apply_table(target, lut)
    previous = measure(target, expected, old, regions)
    candidate = measure(target, expected, new, regions)
    board = panel(folder / "compare.png", {
        "target": {"original": target, "known grade": expected},
        "reference": frames, "13": old, "candidate": new,
    })
    return dict(identities=identities, previous=previous, candidate=candidate,
                pressure=pressure_check(previous, candidate), board=board)


def run(base, out, reverse):
    started = monotonic()
    checks = controls()
    archive = base / "shared-warm-look-shading-bend-a"
    inputs = checked_json(archive / "inputs.json", INPUTS)
    exports = checked_json(archive / "exports.json", EXPORTS)
    fixtures = cohorts(base)
    king = base / "mit-complete-lamp-20261205-a"
    king_exports = checked_json(king / "exports.json", KINGSTON_EXPORTS)
    lut = read_tables(base / "openstill-look-intake-source")[0]["golden-hour"]
    roles = sorted(ROLES, reverse=reverse)

    names = sorted(exports["outputs"], reverse=reverse)
    readings = {}
    for name in names:
        family, fmt = name.split("/")
        readings[name] = {}
        for role in roles:
            path = archive / "inputs" / name / f"{role}.{fmt}"
            value = inputs[family][fmt][role]["input"]
            if value != exports["outputs"][name][role]["reference"]:
                raise ValueError("Reference and archived export input differ")
            readings[name][role] = descriptor(checked_rgb(path, value))
    kin_inputs = king_exports["outputs"][f"mit/{KINGSTON}"]
    readings["kingston"] = {
        role: descriptor(checked_rgb(king / "source" / KINGSTON / f"{role}.png", kin_inputs[role]["reference"]))
        for role in roles
    }

    fitted = {family: fit(readings[f"{family}/png"]) for family in MATCHED}
    choices = {}
    for name, reading in readings.items():
        family = name.split("/")[0]
        available = [fitted[MATCHED[family]]] if family in MATCHED else list(fitted.values())
        choices[name] = {}
        for role, features in reading.items():
            votes = {choose(features["value"], control) for control in available}
            choices[name][role] = votes.pop() if len(votes) == 1 else "fallback"

    out.mkdir()
    reports = {}
    for name in names:
        family, fmt = name.split("/")
        target, regions = fixtures[family][2:4]
        identity = exports["targets"][name]
        if not np.array_equal(target, checked_rgb(archive / "13" / f"identity-{identity}.png",
                                                 exports["identities"][identity])):
            raise ValueError("Normal same-image export changed")
        def paths(role):
            return archive / "inputs" / name / f"{role}.{fmt}", archive / "13" / "cases" / name / f"{role}.png"
        reports[name] = evaluate(name, out, paths, exports["outputs"][name], choices[name], target, regions, lut)
        if monotonic() - started >= BUDGET_SECONDS:
            raise TimeoutError("Development frame budget exhausted")

    for family in sorted(("mit", "gros"), reverse=reverse):
        name = f"{family}/{KINGSTON}"
        target, regions = fixtures[family][2:4]
        identity = king_exports["targets"][name]
        if not np.array_equal(target, checked_rgb(king / "normal" / f"identity-{identity}.png",
                                                 king_exports["identities"][identity])):
            raise ValueError("Kingston same-image export changed")
        def paths(role):
            return king / "source" / KINGSTON / f"{role}.png", king / "normal" / "cases" / name / f"{role}.png"
        reports[name] = evaluate(name, out, paths, king_exports["outputs"][name], choices["kingston"],
                                 target, regions, lut)
        if monotonic() - started >= BUDGET_SECONDS:
            raise TimeoutError("Development frame budget exhausted")

    main = [f"{family}/{fmt}" for family in MATCHED for fmt in FORMATS]
    correct = sum(choices[name][role] == role.split("-")[1] for name in main for role in ROLES)
    exact = sum(reports[name]["candidate"]["exact_gate"] for name in main)
    pressure = all(all(row["pressure"].values()) for name, row in reports.items() if name not in main)
    protocol_sha = sha256(PROTOCOL.read_bytes().replace(b"\r\n", b"\n")).hexdigest()
    report = dict(source=digest(Path(__file__)), protocol=protocol_sha,
                  archives=[INPUTS, EXPORTS, KINGSTON_EXPORTS], controls=checks,
                  calibrated=fitted, reads=readings, choices=choices, results=reports,
                  score=dict(correct=correct, exact=exact, pressure=pressure,
                             passed=correct == 16 and exact == 4 and pressure))
    (out / "results.json").write_text(json.dumps(report, indent=2, sort_keys=True) + "\n", encoding="utf-8")
    print(f"{correct}/16 decisions, {exact}/4 primary frame sets, pressure={pressure}, {monotonic()-started:.2f}s")


if __name__ == "__main__":
    parser = ArgumentParser(description=__doc__)
    parser.add_argument("base", type=Path)
    parser.add_argument("out", type=Path)
    parser.add_argument("--reverse", action="store_true")
    run(**vars(parser.parse_args()))
