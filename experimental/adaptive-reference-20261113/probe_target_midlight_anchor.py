"""Remove only the shared output luma offset and test frozen full-size exports."""

from argparse import ArgumentParser
from pathlib import Path
from time import monotonic

import numpy as np

from build_portrait_product_comparison import ARCHIVES, BASELINES, CODE
from probe_clemons_frontal_warmth import CAPTURES, examine, look
from probe_global_warm_light_look_overlap import LIGHTS, cohorts
from probe_grade_drift_removal import CHANNELS, FILM_REGIONS, evaluate, film_areas
from probe_gros_local_editor_channel import frozen_json
from probe_gros_local_editor_cross import REGIONS, areas_and_weight
from probe_openstill_look_intake import apply_table, read_tables
from probe_portrait_intent_scope import score_tone
from probe_portrait_manual_reach import ORIGINAL_EXPORTS, ORIGINAL_RESULTS
from probe_portrait_published_edits import source_areas
from probe_portrait_white_balance_choice import common_interior
from probe_reference_global_gain_factorization import CLEMONS_EXPORT, CLEMONS_RESULT
from probe_sparks_shared_chroma import LUMA, chroma, render
from probe_target_mirror_chroma import STRENGTH, checked_json, checked_rgb, digest, json_to, panel, save
from probe_warmth_development_workbench import read_export, input_cases, suite_checks
from probe_xy_grid_chroma import warmth_readout
from run_positional_warmth_trial import read_manifest
from spatial_render import finish_spatial


AUTHOR_TONE = "d756aaf356d7ccd57cd724419061b2739f3f1f3e30e5e84beb1013d5ebb54a73"
VERSION = dict(zip(("method", "model"), BASELINES["13"])) | {"code": CODE}
ZONES = Path(__file__).with_name("gros-local-editor-cross-regions.json")
DEADLINE = 240


def fit_offset(target_luma, baseline_luma):
    target_code = np.rint(target_luma * 10000).astype(np.int32)
    baseline_code = np.rint(baseline_luma * 10000).astype(np.int32)
    support = ((target_code >= 320000) & (target_code <= 2230000) &
               (baseline_code >= 160000) & (baseline_code <= 2390000))
    count = int(support.sum())
    offset = float(np.median(baseline_code[support] - target_code[support]) / 10000) if count >= max(512, .05 * support.size) else None
    return offset, count


def adjust(target, baseline, lock=False):
    old = baseline @ LUMA
    target_luma = target @ LUMA
    offset, count = fit_offset(target_luma, old)
    if not lock and (offset is None or offset == 0.):
        return baseline.copy(), dict(offset=offset, supported=count, clipped=0., compressed=0., max_error=0.)
    wanted = target_luma if lock else old - offset
    light = np.clip(wanted, 0., 255.)
    result, compressed = render(chroma(baseline, old), light)
    max_error = float(np.abs(result @ LUMA - light).max())
    if max_error > .50001:
        raise ValueError("Luma replay exceeded RGB8 quantization")
    return result, dict(offset=offset, supported=count, clipped=float(((wanted < -1e-12) | (wanted > 255. + 1e-12)).mean()),
                        compressed=compressed, max_error=max_error)


def controls():
    target = np.full((32, 32, 3), 128, dtype=np.uint8)
    points = np.tile(np.array([[[99, 91, 82], [118, 109, 97]]], np.uint8), (32, 16, 1))
    anchored, record = adjust(target, points)
    assert record["supported"] == target.shape[0] * target.shape[1] and record["clipped"] == 0.
    np.testing.assert_allclose((anchored @ LUMA) - (points @ LUMA), -record["offset"], atol=.50001)
    untouched, trace = adjust(target, target)
    np.testing.assert_array_equal(untouched, target)
    assert trace["offset"] == 0.
    unsupported = np.zeros_like(target)
    unchanged, trace = adjust(unsupported, points)
    np.testing.assert_array_equal(unchanged, points)
    assert trace["offset"] is None
    plain = np.full((32, 32, 3), 120, np.uint8)
    brightened, trace = adjust(plain, plain + 12)
    assert trace["offset"] == 12.
    np.testing.assert_array_equal(plain, brightened)


def verify_identity(root, receipt, identity, target):
    same = read_export(root / "13" / f"identity-{identity}.png", receipt["identities"][identity], target.shape)
    np.testing.assert_array_equal(target, same)
    np.testing.assert_array_equal(target, adjust(target, same)[0])


def frames_for(base, root, receipt, target, target_path, name, references, out, lock=False):
    out.mkdir(parents=True)
    identity = receipt["targets"][name]
    assert digest(target_path) == identity
    verify_identity(root, receipt, identity, target)
    source = receipt["outputs"][name]
    frames = {"13": {}, "anchor": {}}
    if lock:
        frames["lock"] = {}
    rows = {}
    for role, reference in references.items():
        row = source[role]
        if row["reference"] != reference or row["analysis"] != VERSION:
            raise ValueError(f"Reference or 13 route changed: {name}/{role}")
        path = root / "13/cases" / name / f"{role}.png"
        baseline = read_export(path, row["output"], target.shape)
        frames["13"][role] = baseline
        rows[role] = dict(baseline_path=path.relative_to(base).as_posix(), baseline=row["output"], arms={})
        for arm in frames:
            if arm == "13":
                continue
            output, trace = adjust(target, baseline, lock=arm == "lock")
            destination = out / arm / f"{role}.png"
            destination.parent.mkdir(exist_ok=True)
            rows[role]["arms"][arm] = dict(trace, sha=save(destination, output))
            frames[arm][role] = output
    return frames, dict(target=identity, path=target_path.relative_to(base).as_posix(), roles=rows)


def portrait_masks(target, name, bounds):
    return areas_and_weight(bounds["3"], bounds["screen"])[0] if name == "gros" else source_areas(target)


def portrait_endpoints(target, expected, images, masks, captures):
    output = {}
    for zone, mask in masks.items():
        output[zone] = {}
        for capture in captures:
            endpoints = {}
            for role, wanted in (("off", target), ("on", expected)):
                delta = np.subtract(images[f"{capture}-{role}"][mask], wanted[mask], dtype=np.int16)
                endpoints[role] = dict(rgb=float(np.abs(delta).mean()), luma=float(np.abs(delta @ LUMA).mean()))
            output[zone][capture] = endpoints
    return output


def clemons(base, out, bounds):
    root = base / "clemons-frontal-warmth-a"
    history = checked_json(root / "results.json", CLEMONS_RESULT)
    images = checked_json(root / "exports.json", CLEMONS_EXPORT)["13"]
    assert history["exports"] == CLEMONS_EXPORT and history["strength"] == STRENGTH
    refs = {f"{capture}-{role}": states[role] for capture, states in history["inputs"].items()
            for role in ("off", "on")}
    assert all(digest(root / "inputs" / f"{role}.png") == sha for role, sha in refs.items())
    cases, traces = {}, {}
    for name in ("gros", "linus"):
        target_path = base / "portrait-white-balance-choice-a/inputs" / f"{name}.png"
        target = checked_rgb(target_path, images["targets"][name])
        expected = finish_spatial(target, look(target), STRENGTH)
        masks = {key: val for key, val in portrait_masks(target, name, bounds).items() if key.startswith(("cheek", "screen"))}
        frames, traces[name] = frames_for(base, root, images, target, target_path, name, refs, out / name, lock=True)
        cases[name] = {}
        for group, states in CAPTURES.items():
            aliases = [f"{group}-{index}" for index in states]
            cases[name][group] = {}
            for arm, variants in frames.items():
                scores = examine(target, expected, variants, masks, aliases)
                if arm == "13" and scores != history["scores"][name][group]["13"]:
                    raise ValueError("Frozen portrait score changed")
                ends = portrait_endpoints(target, expected, variants, masks, aliases)
                joint = all(row["passed"] for row in scores.values())
                absolute = joint and all(cell["rgb"] <= 3 for zone in ends.values()
                                         for rows in zone.values() for cell in rows.values())
                cases[name][group][arm] = dict(scores=scores, endpoints=ends, joint=joint, absolute=absolute)
            panel(out / f"{name}-{group}.png", {"target": {"original": target, "expected": expected},
                                               **{f"{arm}/on": {key: states[key + "-on"] for key in aliases}
                                                  for arm, states in frames.items()}})
    return cases, traces


def workbench(base, out):
    directory, exp, history = ARCHIVES["lamp"]
    root = base / directory
    receipt = checked_json(root / "exports.json", exp)["13"]
    published = checked_json(root / "results.json", history)
    assert published["output_receipt"] == exp and published["strength"] == STRENGTH
    manifest = read_manifest()
    archives = {key: (base / folder, checked_json(base / folder / "results.json", identity))
                for key, (folder, identity) in CHANNELS.items()}
    cases, traces = {}, {}
    for name, case in input_cases(base, archives, manifest).items():
        target = checked_rgb(case.target.path, case.target.sha256)
        refs = {role: picture.sha256 for role, picture in case.references.items()}
        frames, traces[name] = frames_for(base, root, receipt, target, case.target.path, name, refs, out / name)
        areas, _ = evaluate(name, base, target, frames, manifest, archives)
        if areas["13"] != published["cases"][name]["regions"]["13"]:
            raise ValueError(f"Frozen workbench score changed: {name}")
        old, new = (suite_checks(name.split("/")[0], areas[arm]) for arm in frames)
        cases[name] = dict(passed={arm: all(item["passed"] for item in values.values()) for arm, values in areas.items()},
                           lost=[key for key in old if old[key] and not new[key]],
                           gained=[key for key in old if new[key] and not old[key]])
    return cases, traces


def authors(base, out, bounds, kind):
    if kind == "warmth":
        folder, identity, _ = ARCHIVES["authored"]
        root = base / folder
        receipt = checked_json(root / "exports.json", identity)["13"]
        roles = ("window", "wall")
    else:
        root = base / "portrait-author-tonal-a"
        receipt = checked_json(root / "results.json", AUTHOR_TONE)["exports"]["13"]
        roles = ("first", "second")
    cases, traces = {}, {}
    for name in ("gros", "linus"):
        target_path = root / "inputs" / f"{name}.png"
        target = checked_rgb(target_path, receipt["targets"][name])
        refs = {role: receipt["outputs"][name][role]["reference"] for role in roles}
        for role, sha in refs.items():
            assert digest(root / "inputs" / f"{role}.png") == sha
        frames, traces[name] = frames_for(base, root, receipt, target, target_path, name, refs, out / name)
        masks = portrait_masks(target, name, bounds)
        common = common_interior(*(value for group in frames.values() for value in group.values()))
        if kind == "warmth":
            cases[name] = {zone: dict(coverage=float(common[mask].mean()),
                                      **{arm: warmth_readout(states, common & mask) for arm, states in frames.items()})
                           for zone, mask in masks.items() if zone.startswith("cheek")}
        else:
            cases[name] = {zone: {arm: float(np.median(np.subtract(states[roles[1]][mask], states[roles[0]][mask],
                                                                   dtype=np.int16) @ LUMA))
                                  for arm, states in frames.items()} for zone, mask in masks.items()}
        panel(out / f"{name}.png", {"target": {"original": target}, **frames})
    return cases, traces


def lift_shadows(base, out):
    root = base / "partial-palette-transport-a"
    receipt = checked_json(root / "exports.json", ORIGINAL_EXPORTS)
    previous = checked_json(root / "results.json", ORIGINAL_RESULTS)
    tables, records, _ = read_tables(base / "openstill-look-intake-source")
    table = "lift-shadows"
    if records[table] != previous["looks"][table]:
        raise ValueError("Known shadow lift grade changed")
    cases, traces = {}, {}
    for name, (_, _, target, masks, _) in cohorts(base).items():
        expected = apply_table(target, tables[table])
        refs = {f"{lamp}-{mode}": receipt["outputs"][name][f"{lamp}-{mode}"]["reference"]
                for lamp in LIGHTS for mode in ("off", table)}
        target_path = root / "source" / name / "target.png"
        for role, sha in refs.items():
            assert digest(target_path.parent / f"{role}.png") == sha
        frames, traces[name] = frames_for(base, root, receipt, target, target_path, name, refs, out / name)
        cases[name] = {arm: score_tone(target, expected, {role.replace(table, "on"): frame for role, frame in images.items()}, masks)
                       for arm, images in frames.items()}
    return cases, traces


def exact_film(base, out):
    folder, identity = CHANNELS["film"]
    archive = base / folder
    history = checked_json(archive / "results.json", identity)
    bounds = checked_json(ZONES.with_name("gros-portrait-light-regions.json"), FILM_REGIONS)
    cases, traces = {}, {}
    for name in ("01", "02", "03"):
        slug = next(key for key in sorted(history["cases"]) if key.startswith(name + "-from-"))
        before_path = archive / f"{name}-cold-off.png"
        expected_path = archive / f"{slug}-expected.png"
        before_hash = history["inputs"][f"{name}-cold"]["hashes"]["off"]
        expected_hash = history["cases"][slug]["expected_sha"]
        before = checked_rgb(before_path, before_hash)
        expected = checked_rgb(expected_path, expected_hash)
        result, proof = adjust(before, expected)
        folder = out / name / "anchor"
        folder.mkdir(parents=True)
        image_digest = save(folder / "exact.png", result)
        areas = film_areas(bounds[name]["cold"], bounds["screen"], before.shape[:2])
        ideal = np.subtract(expected, before, dtype=np.float64)
        measured = np.subtract(result, before, dtype=np.float64)
        rows = {}
        for label, area in areas.items():
            reference, observed = ideal[area], measured[area]
            power = np.vdot(reference, reference)
            projection = float(np.vdot(reference, observed) / power) if power else None
            error = float(np.abs(observed - reference).mean())
            rows[label] = dict(mae=error, projection=projection,
                               passed=projection is not None and .75 <= projection <= 1.25 and error <= 3.)
        cases[name] = rows
        traces[name] = dict(target=before_hash, path=before_path.relative_to(base).as_posix(),
                            roles={"exact": dict(baseline_path=expected_path.relative_to(base).as_posix(), baseline=expected_hash,
                                                 arms={"anchor": dict(proof, sha=image_digest)})})
    return cases, traces


def describe_clemons(rows):
    old_style = new_style = lost = 0
    drift = stable = True
    joint = absolute = warning_luma = 0
    for name, groups in rows.items():
        for group, arms in groups.items():
            old, new = (arms[key] for key in ("13", "anchor"))
            joint += new["joint"] and not old["joint"]
            absolute += new["absolute"]
            if (name, group) != ("gros", "09"):
                def worst(arm):
                    return max(item["on"]["luma"] for zone in arm["endpoints"].values() for item in zone.values())
                warning_luma += worst(new) <= .75 * worst(old)
            for zone, previous in old["scores"].items():
                score = new["scores"][zone]
                for step, row in previous["styles"].items():
                    still = score["styles"][step]["passed"]
                    old_style += row["passed"]
                    new_style += still
                    lost += row["passed"] and not still
                drift &= all(score["drift_rgb"][key] <= value + 1. for key, value in previous["drift_rgb"].items())
                stable &= all(score["capture"][key]["chroma"] <= row["chroma"] + 1.
                              for key, row in previous["capture"].items())
    assert old_style == 12
    return dict(old_styles=old_style, styles=new_style, lost_styles=lost, joint=joint, absolute=absolute,
                large_luma_groups_improved=warning_luma, drift_preserved=drift, capture_preserved=stable,
                passed=bool(new_style > old_style and not lost and absolute and joint and warning_luma == 3 and drift and stable))


def gates(records):
    warm, dark = records["author_warmth"], records["author_tone"]
    warmth = all(row["coverage"] >= .5 and row["anchor"] is not None and row["anchor"]["linear_rb"] > 0.
                 and row["anchor"]["rb"] >= row["13"]["rb"] - 1. for group in warm.values() for row in group.values())
    darkening = all(row["anchor"] < 0. and .75 * abs(row["13"]) <= abs(row["anchor"]) <= 1.25 * abs(row["13"])
                    for group in dark.values() for row in group.values())
    lift_style, lift_error = [], []
    for source in records["lift_shadows"].values():
        for zone, record in source["13"].items():
            for lamp, old in record["lights"].items():
                value = source["anchor"][zone]["lights"][lamp]
                if old["luma_projection"] is not None and .75 <= old["luma_projection"] <= 1.25:
                    lift_style.append(.75 <= value["luma_projection"] <= 1.25)
                lift_error.append(value["after_luma_mae"] <= old["after_luma_mae"] + 1.)
    work = records["workbench"]
    film = all(zone["passed"] for group in records["exact_film"].values() for zone in group.values())
    check = dict(author_warmth=warmth, author_darkening=darkening, exact_film_preserved=film,
                 lift_no_lost_response=bool(lift_style) and all(lift_style),
                 lift_no_extra_error=all(lift_error), workbench_new_combo=any(row["passed"]["anchor"] and not row["passed"]["13"] for row in work.values()),
                 workbench_no_lost_checks=not any(row["lost"] for row in work.values()))
    portraits = describe_clemons(records["clemons"])
    return dict(check, clemons=portraits, passed=all(check.values()) and portraits["passed"])


def run(base, out):
    started = monotonic()
    controls()
    assert STRENGTH == .8
    bounds = frozen_json(ZONES, REGIONS)
    out.mkdir()
    plan = {"clemons": (clemons, (bounds,)), "workbench": (workbench, ()),
            "author_warmth": (authors, (bounds, "warmth")), "author_tone": (authors, (bounds, "tone")),
            "lift_shadows": (lift_shadows, ()), "exact_film": (exact_film, ())}
    measurements, receipts = {}, {}
    for name, (execute, args) in plan.items():
        measurements[name], receipts[name] = execute(base, out / name, *args)
        print(name, flush=True)
        if monotonic() - started > DEADLINE:
            raise TimeoutError("Target luma anchor comparison exceeded its budget")
    verdict = gates(measurements)
    json_to(out / "results.json", dict(gates=verdict, measurements=measurements, receipts=receipts))
    print(verdict, flush=True)


if __name__ == "__main__":
    parser = ArgumentParser(description=__doc__)
    parser.add_argument("base", type=Path)
    parser.add_argument("out", type=Path)
    cli = parser.parse_args()
    run(cli.base, cli.out)
