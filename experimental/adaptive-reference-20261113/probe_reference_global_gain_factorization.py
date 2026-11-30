"""Render the frozen spatial model with an explicit global chroma gain branch."""

from argparse import ArgumentParser
from pathlib import Path
from time import monotonic

import numpy as np
from PIL import Image
import torch

from build_portrait_product_comparison import ARCHIVES, BASELINES, CODE
from probe_clemons_frontal_warmth import CAPTURES, examine, look
from probe_grade_drift_removal import CHANNELS, evaluate
from probe_gros_local_editor_channel import frozen_json
from probe_gros_local_editor_cross import REGIONS, areas_and_weight
from probe_hdm_hdr_equal_luminance import encode, linear_rgb
from probe_portrait_published_edits import source_areas
from probe_portrait_white_balance_choice import common_interior
from probe_target_mirror_chroma import CHECKPOINT, STRENGTH, checked_json, checked_rgb, digest, json_to, panel, save
from probe_warmth_development_workbench import Case, Picture, input_cases, read_export, suite_checks
from probe_xy_grid_chroma import recolor, warmth_readout
from run_positional_warmth_trial import read_manifest
from spatial_render import SpatialEngine, finish_spatial


CLEMONS_RESULT = "e852ad639abff2bd8df348552a75946a92b790831a84b219b87bb108fffeb1c3"
CLEMONS_EXPORT = "9d2cad6607dbaee560d0f10d91f87be5d981f0c7cb32cd847f8445fd7c166684"
BUDGET = 360


def log_center(pixels):
    return np.median(np.log(pixels[:, (0, 2)] / pixels[:, 1, None]), axis=0)


def center(image):
    thumb = Image.fromarray(image)
    thumb.thumbnail((512, 512), Image.Resampling.BILINEAR)
    pixels = np.asarray(thumb)
    green = pixels[..., 1]
    valid = (green >= 64) & (green <= 223) & np.all((pixels >= 16) & (pixels <= 239), axis=-1)
    count = int(valid.sum())
    fraction = float(valid.mean())
    value = log_center(linear_rgb(pixels[valid])) if count >= 256 and fraction >= .05 else None
    return value, fraction


def apply_gain(pixels, difference):
    return pixels * np.exp([difference[0], 0., difference[1]])


def control():
    colored = np.array([[.2, .3, .4], [.45, .55, .6], [.25, .24, .23]])
    change = np.array([.14, -.09])
    adjusted = apply_gain(colored, change)
    np.testing.assert_allclose(log_center(adjusted) - log_center(colored), change, atol=1e-14, rtol=0)
    np.testing.assert_allclose(apply_gain(adjusted, -change), colored, atol=1e-14, rtol=0)


def candidate(engine, target, reference, old, target_center, target_coverage):
    donor, coverage = center(reference)
    delta = None if donor is None or target_center is None else donor - target_center
    trace = dict(target_support=target_coverage, reference_support=coverage,
                 gain=delta.tolist() if delta is not None else None)
    if delta is None or float(np.abs(delta).max()) > .5 or np.array_equal(reference, target):
        return old.copy(), dict(trace, applied=False, ref_clip=0., max_luma_error=0.)
    canonical = apply_gain(linear_rgb(reference), -delta)
    grade = finish_spatial(target, engine.prepare(target, encode(canonical)).apply(target), STRENGTH)
    adjusted = apply_gain(linear_rgb(grade), STRENGTH * delta)
    converted, details = recolor(old, encode(adjusted))
    return converted, dict(trace, **details, applied=True, ref_clip=float(np.any(canonical > 1., axis=-1).mean()),
                           output_gain_clip=float(np.any(adjusted > 1., axis=-1).mean()))


def run_case(engine, archive, evidence, case, name, out, deadline):
    source = checked_rgb(case.target.path, case.target.sha256)
    center_of_target, support = center(source)
    if evidence["targets"][name] != case.target.sha256:
        raise ValueError(f"Frozen target changed: {name}")
    folder = out / name
    folder.mkdir(parents=True)
    old, updated, records = {}, {}, {}
    for index, (state, picture) in enumerate(case.references.items()):
        if monotonic() > deadline:
            raise TimeoutError("Study exceeded its budget")
        entry = evidence["outputs"][name][state]
        route, model = BASELINES["13"]
        if entry["reference"] != picture.sha256 or entry["analysis"] != dict(method=route, model=model, code=CODE):
            raise ValueError("Frozen route or reference changed")
        previous = read_export(archive / "13/cases" / name / f"{state}.png", entry["output"], source.shape)
        ref = checked_rgb(picture.path, picture.sha256)
        if index == 0:
            replay = finish_spatial(source, engine.prepare(source, ref).apply(source), STRENGTH)
            np.testing.assert_array_equal(previous, replay)
        new, stats = candidate(engine, source, ref, previous, center_of_target, support)
        old[state], updated[state] = previous, new
        records[state] = dict(stats, baseline=entry["output"], output=save(folder / f"{state}.png", new))
    identity = case.target.sha256
    historic = read_export(archive / "13" / f"identity-{identity}.png", evidence["identities"][identity], source.shape)
    value, _ = candidate(engine, source, source, historic, center_of_target, support)
    np.testing.assert_array_equal(value, source)
    return source, {"baseline": old, "candidate": updated}, records


def case_with_frozen_target(archive, evidence, name, references):
    target = Picture(archive / "inputs" / f"{name}.png", evidence["targets"][name])
    return Case(target, references, {})


def canonical_delta(refs, traces, pair):
    original = [checked_rgb(refs[role].path, refs[role].sha256) for role in pair]
    membership = [traces[role]["applied"] for role in pair]
    after = None
    if all(membership):
        adjusted = [encode(apply_gain(linear_rgb(image), -np.asarray(traces[role]["gain"])))
                    for image, role in zip(original, pair)]
        after = float(np.abs(np.subtract(*adjusted, dtype=np.int16)).mean())
    return dict(applied=membership, before=float(np.abs(np.subtract(*original, dtype=np.int16)).mean()), after=after)


def evaluate_workbench(engine, base, out, deadline):
    manifest = read_manifest()
    archives = {name: (base / folder, checked_json(base / folder / "results.json", identity))
                for name, (folder, identity) in CHANNELS.items()}
    cases = input_cases(base, archives, manifest)
    directory, receipt, history = ARCHIVES["lamp"]
    archive = base / directory
    baseline = checked_json(archive / "results.json", history)
    if baseline["strength"] != STRENGTH or baseline["output_receipt"] != receipt:
        raise ValueError("Unexpected workbench baseline")
    evidence = checked_json(archive / "exports.json", receipt)["13"]
    results, exports = {}, {}
    for name, case in cases.items():
        target, frames, exports[name] = run_case(engine, archive, evidence, case, name, out, deadline)
        regions, expected = evaluate(name, base, target, frames, manifest, archives)
        if regions["baseline"] != baseline["cases"][name]["regions"]["13"]:
            raise ValueError(f"Frozen score changed: {name}")
        suite = name.split("/")[0]
        old, new = (suite_checks(suite, regions[arm]) for arm in ("baseline", "candidate"))
        results[name] = dict(baseline=all(row["passed"] for row in regions["baseline"].values()),
                             candidate=all(row["passed"] for row in regions["candidate"].values()),
                             gained=[key for key in old if new[key] and not old[key]],
                             lost=[key for key in old if old[key] and not new[key]])
        if name in ("skin/3-from-2", "wall/mit", "film/03-from-02"):
            panel(out / name / "comparison.png", {"target": {"original": target, "expected": expected}, **frames})
        print(name, flush=True)
    return results, exports


def evaluate_clemons(engine, base, out, bounds, deadline):
    archive = base / "clemons-frontal-warmth-a"
    source = base / "portrait-white-balance-choice-a"
    previous = checked_json(archive / "results.json", CLEMONS_RESULT)
    receipts = checked_json(archive / "exports.json", CLEMONS_EXPORT)["13"]
    if previous["exports"] != CLEMONS_EXPORT or previous["strength"] != STRENGTH:
        raise ValueError("Unexpected published capture report")
    refs = {f"{capture}-{role}": Picture(archive / "inputs" / f"{capture}-{role}.png", row[role])
            for capture, row in previous["inputs"].items() for role in ("off", "on")}
    reports, exports, input_checks = {}, {}, {}
    for name in ("gros", "linus"):
        case = case_with_frozen_target(source, receipts, name, refs)
        image, frames, exports[name] = run_case(engine, archive, receipts, case, name, out, deadline)
        input_checks[name] = {alias: canonical_delta(refs, exports[name], (f"{alias}-off", f"{alias}-on"))
                              for alias in previous["inputs"]}
        expected = finish_spatial(image, look(image), STRENGTH)
        zones = areas_and_weight(bounds["3"], bounds["screen"])[0] if name == "gros" else source_areas(image)
        masks = {zone: mask for zone, mask in zones.items() if zone.startswith(("cheek", "screen"))}
        reports[name] = {}
        for group, identities in CAPTURES.items():
            aliases = [f"{group}-{frame}" for frame in identities]
            series = {arm: examine(image, expected, choices, masks, aliases) for arm, choices in frames.items()}
            if series["baseline"] != previous["scores"][name][group]["13"]:
                raise ValueError("Existing portrait response did not reproduce")
            reports[name][group] = series
            board = {"target": {"original": image, "intended": expected}}
            for arm, choices in frames.items():
                for role in ("off", "on"):
                    board[f"{arm}/{role}"] = {alias: choices[f"{alias}-{role}"] for alias in aliases}
            panel(out / f"{name}-{group}.png", board)
    return reports, exports, input_checks


def evaluate_author(engine, base, out, bounds, deadline):
    folder, export_receipt, history = ARCHIVES["authored"]
    archive = base / folder
    result = checked_json(archive / "results.json", history)
    if result["exports"] != export_receipt:
        raise ValueError("Unexpected author baseline")
    receipts = checked_json(archive / "exports.json", export_receipt)["13"]
    reports, exports, input_checks = {}, {}, {}
    for name in ("gros", "linus"):
        roles = receipts["outputs"][name]
        refs = {role: Picture(archive / "inputs" / f"{role}.png", roles[role]["reference"]) for role in ("window", "wall")}
        case = case_with_frozen_target(archive, receipts, name, refs)
        original, frames, exports[name] = run_case(engine, archive, receipts, case, name, out, deadline)
        input_checks[name] = canonical_delta(refs, exports[name], ("window", "wall"))
        masks = areas_and_weight(bounds["3"], bounds["screen"])[0] if name == "gros" else source_areas(original)
        common = common_interior(*(img for arm in frames.values() for img in arm.values()))
        reports[name] = {zone: dict(coverage=float(common[mask].mean()),
                                    **{arm: warmth_readout(images, common & mask) for arm, images in frames.items()})
                         for zone, mask in masks.items() if zone.startswith("cheek")}
        panel(out / f"{name}.png", {"target": {"original": original}, **frames})
    return reports, exports, input_checks


def gates(workbench, clemons, author, author_files):
    old_styles, new_styles, preserved = 0, 0, True
    face_reduced, drift_ok, whites_preserved = True, True, True
    for name, group in clemons.items():
        for case in group.values():
            old, new = case["baseline"], case["candidate"]
            for zone, row in old.items():
                new_zone = new[zone]
                for state, status in row["styles"].items():
                    prior, current = status["passed"], new_zone["styles"][state]["passed"]
                    old_styles += prior
                    new_styles += current
                    preserved &= current or not prior
                drift_ok &= all(new_zone["drift_rgb"][state] <= val + 1. for state, val in row["drift_rgb"].items())
                if zone.startswith("screen"):
                    old_span = max(r["chroma"] for r in row["capture"].values())
                    new_span = max(r["chroma"] for r in new_zone["capture"].values())
                    whites_preserved &= new_span <= old_span + 1.
            if name == "gros":
                worst = [max(r["chroma"] for zone, row in arm.items() if zone.startswith("cheek")
                             for r in row["capture"].values()) for arm in (old, new)]
                face_reduced &= worst[1] <= worst[0] * .75
    if old_styles != 12:
        raise ValueError("Frozen twelve passing style checks changed")
    author_good = all(row["coverage"] >= .5 and row["candidate"]["linear_rb"] > 0 and
                      row["candidate"]["rb"] >= row["baseline"]["rb"] - 1.
                      for source in author.values() for row in source.values())
    author_good &= all(item["applied"] for source in author_files.values() for item in source.values())
    return dict(new_complete=any(row["candidate"] and not row["baseline"] for row in workbench.values()),
                old_workbench_checks_preserved=not any(row["lost"] for row in workbench.values()),
                clemons_style_improvement=new_styles > old_styles and preserved, clemons_style_passes=new_styles,
                clemons_face_reduction=face_reduced, clemons_whites_preserved=whites_preserved,
                clemons_no_extra_drift=drift_ok, author_warmth_preserved=author_good)


def run(base, out):
    deadline = monotonic() + BUDGET
    control()
    torch.set_num_threads(4)
    if STRENGTH != .8:
        raise ValueError("Expected the fixed 80 percent strength")
    model = SpatialEngine("multiref-v1")
    if model.checkpoint_sha != CHECKPOINT:
        raise ValueError("Expected original 13-series checkpoint")
    bounds = frozen_json(Path(__file__).with_name("gros-local-editor-cross-regions.json"), REGIONS)
    out.mkdir()
    work, old_exports = evaluate_workbench(model, base, out / "workbench", deadline)
    clemons, new_exports, clemons_inputs = evaluate_clemons(model, base, out / "clemons", bounds, deadline)
    author, author_exports, author_inputs = evaluate_author(model, base, out / "author", bounds, deadline)
    decisions = gates(work, clemons, author, author_exports)
    if monotonic() > deadline:
        raise TimeoutError("Study exceeded its budget")
    script = Path(__file__)
    json_to(out / "results.json", dict(checkpoint=CHECKPOINT, strength=STRENGTH, script=digest(script),
                                      protocol=digest(script.with_name("reference-global-gain-factorization-protocol.md")),
                                      workbench=work, clemons=clemons, author=author, gates=decisions,
                                      input_pairs=dict(clemons=clemons_inputs, author=author_inputs),
                                      exports=dict(workbench=old_exports, clemons=new_exports, author=author_exports)))
    print(decisions, flush=True)


if __name__ == "__main__":
    parser = ArgumentParser(description=__doc__)
    parser.add_argument("base", type=Path)
    parser.add_argument("out", type=Path)
    args = parser.parse_args()
    run(args.base, args.out)
