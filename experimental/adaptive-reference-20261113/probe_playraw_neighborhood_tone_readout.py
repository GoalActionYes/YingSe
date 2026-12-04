"""Screen inference from single-reference neighborhood tone weights."""

from argparse import ArgumentParser
from pathlib import Path
import os

import numpy as np
from PIL import Image

from probe_global_warm_light_look_overlap import cohorts
from probe_lutbench_shared_look_coverage import measure
from probe_playraw_neighborhood_tone_replay import (
    BASELINE_SHA, INPUT_SHA, PAIRS, REGIONS, fit, guided, maps, read_record, render, weights,
)
from probe_rawmakase_warm_portraits import areas_for
from probe_rawtherapee_portrait_toning import CLI_HASH
from probe_signature_portrait_opposed_grades import passed_image
from probe_target_mirror_chroma import checked_rgb, json_to, panel, save
from probe_warmth_development_workbench import STRENGTH
from render_rawtherapee_sky_pair import check, render as develop_raw
from spatial_render import finish_spatial
from triplet_color import to_srgb


DEVELOPMENT = "rawmakase-warm-portrait-source-a"
SOURCES_SHA = "b8f1f7a51e2b495846e5c3ddf9cf94211a62276ce52600dc990a550f22efefde"
PREPARED = "playraw-shadows-highlights-20261204-a"
ARCHIVED = "playraw-shadows-highlights-workbench-20261204-a"
PP3 = {
    "off": "4bb8c7720038eace7e71245b0f66ce36cf57a9fef0370d5938c4d23bf4339743",
    "on": "9c75f53cac2649e42fe8e4b4f15470ce08a5f7cb7b75f39c9d49e3b3012cdd5c",
}


def prepare(base, cli, out):
    check(cli, CLI_HASH)
    source = base / DEVELOPMENT
    known = read_record(source / "dng-sources.json", SOURCES_SHA)
    out.mkdir()
    profiles = {phase: base / PREPARED / f"wedding-{phase}-native.pp3" for phase in PP3}
    for phase, profile in profiles.items():
        check(profile, PP3[phase])
    env = dict(os.environ, RT_SETTINGS=str(out / "settings"), RT_CACHE=str(out / "cache"), OMP_NUM_THREADS="1")
    identities = {}
    for item in known:
        raw = source / item["file"]
        check(raw, item["sha256"])
        identity = raw.name.split("-", 1)[0]
        kinds = {}
        with Image.open(raw.with_suffix(".jpg")) as published:
            aspect = published.width / published.height
        for phase, profile in profiles.items():
            native = out / f"{identity}-{phase}-native.png"
            develop_raw(cli, raw, profile, native, env)
            with Image.open(native) as image:
                if abs(image.width / image.height / aspect - 1) > .05 or not image.info.get("icc_profile"):
                    raise ValueError(f"Unexpected rendered orientation or ICC: {native.name}")
                # RawTherapee has already oriented these pixels but copies the DNG orientation flag.
                oriented = Image.fromarray(np.asarray(image))
                oriented.info["icc_profile"] = image.info["icc_profile"]
                frame = np.asarray(to_srgb(oriented)[0])
            kinds[phase] = save(out / f"{identity}-{phase}.png", frame)
        identities[identity] = {"raw": item, "images": kinds}
    json_to(out / "inputs.json", {"raw_catalog": SOURCES_SHA, "profiles": PP3, "cases": identities})


def evidence_vector(image):
    light, local = weights(image)
    filtered = guided(light, local, round(.075 * max(light.shape)))
    delta = (filtered - local).reshape(-1, 2)
    groups = np.array_split(np.argsort(light.ravel(), kind="stable"), 4)
    return np.concatenate([np.r_[delta[group].mean(axis=0), np.abs(delta[group]).mean(axis=0)] for group in groups])


def calibrate(folder, receipt):
    params, before_vectors, after_vectors = [], [], []
    for name, item in sorted(receipt["cases"].items()):
        before, after = (checked_rgb(folder / f"{name}-{phase}.png", item["images"][phase]) for phase in PP3)
        yy, xx = np.indices(before.shape[:2])
        params.append(fit(before, after, maps(before)["guided"], (xx // 16 + yy // 16) % 2 == 0))
        before_vectors.append(evidence_vector(before))
        after_vectors.append(evidence_vector(after))
    start = np.mean(before_vectors, axis=0)
    direction = np.mean(after_vectors, axis=0) - start
    if float(np.linalg.norm(direction)) < 1e-5:
        raise ValueError("Calibration has no repeatable mean direction")
    return np.mean(params, axis=0), start, direction


def select(target, reference, parameters, start, direction):
    if np.array_equal(target, reference):
        return target, target, None
    score = float((evidence_vector(reference) - start) @ direction / (direction @ direction))
    always = finish_spatial(target, render(target, maps(target)["guided"], parameters), STRENGTH)
    return (always if score >= .5 else target), always, score


def scores(frame, original, truth, areas):
    result = {name: measure(frame, original, truth, area) for name, area in areas.items()}
    return {"regions": result, "passed": passed_image(result)}


def run(base, calibration, expected_receipt, output, reverse):
    prepared = base / PREPARED
    sources = read_record(prepared / "inputs.json", INPUT_SHA)
    archive = base / ARCHIVED
    old = read_record(archive / "evidence.json", BASELINE_SHA)
    calibration_receipt = read_record(calibration / "inputs.json", expected_receipt)
    params, start, direction = calibrate(calibration, calibration_receipt)
    output.mkdir()
    positives, negatives, frames = {}, {}, {}
    for name, donor in PAIRS[::(-1 if reverse else 1)]:
        target = checked_rgb(prepared / f"{name}-off.png", sources["cases"][name]["images"]["off"])
        for phase in PP3:
            ref = checked_rgb(prepared / f"{donor}-{phase}.png", sources["cases"][donor]["images"][phase])
            automatic, always, score = select(target, ref, params, start, direction)
            key = f"{name}-from-{donor}-{phase}"
            identities = {label: save(output / f"{key}-{label}.png", frame)
                          for label, frame in (("auto", automatic), ("always", always))}
            frames[key] = (name, target, ref, phase, identities, score)
        identity, _, _ = select(target, target, params, start, direction)
        np.testing.assert_array_equal(identity, target)
    for family, (refs, _, target, areas, identities) in sorted(cohorts(base).items()):
        negatives[family] = {}
        for role, ref in refs.items():
            auto, _, score = select(target, ref, params, start, direction)
            key = f"{family}-{role}"
            same = np.array_equal(auto, target)
            negatives[family][role] = {"reference": identities[role], "target": identities["target"],
                                       "score": score, "identity": same, "scores": scores(auto, target, target, areas),
                                       "sha256": save(output / f"{key}.png", auto)}
    json_to(output / "renders.json", {name: value[-2] for name, value in sorted(frames.items())})
    boxes = read_record(REGIONS, old["regions_sha256"])
    boards = {}
    for key, (name, target, ref, phase, identities, score) in sorted(frames.items()):
        desired = checked_rgb(prepared / f"{name}-on.png", sources["cases"][name]["images"]["on"])
        truth = target if phase == "off" else finish_spatial(target, desired, STRENGTH)
        areas = areas_for(target, boxes[name])
        renders = {arm: checked_rgb(output / f"{key}-{arm}.png", sha) for arm, sha in identities.items()}
        old_case = old["cases"][key]
        baselines = {arm: {"regions": old_case["scores"][arm], "passed": old_case["passes"][arm]}
                     for arm in ("13", "half")}
        positives[key] = {"score": score, "phase": phase, "hashes": identities,
                          "matches_original": np.array_equal(renders["auto"], target),
                          **baselines, **{arm: scores(frame, target, truth, areas) for arm, frame in renders.items()}}
        boards[key] = {"reference": ref, "original": target, "automatic": renders["auto"],
                       "fixed-on": renders["always"], "desired": truth}
    strip = panel(output / "compare.png", boards)
    json_to(output / "evidence.json", {"calibration": expected_receipt, "threshold": .5, "start": start.tolist(),
                                     "direction": direction.tolist(), "fixed_coefficients": params.tolist(),
                                     "fits": positives, "real_lamps": negatives, "board_sha256": strip})
    for name, row in positives.items():
        print(name, round(row["score"], 3), row["auto"]["passed"], row["always"]["passed"], flush=True)
    for name, row in negatives.items():
        print(name, {state: (round(info["score"], 3), info["identity"]) for state, info in row.items()}, flush=True)


if __name__ == "__main__":
    parser = ArgumentParser(description=__doc__)
    actions = parser.add_subparsers(dest="action", required=True)
    prep = actions.add_parser("prepare")
    prep.add_argument("base", type=Path)
    prep.add_argument("cli", type=Path)
    prep.add_argument("output", type=Path)
    execute = actions.add_parser("run")
    execute.add_argument("base", type=Path)
    execute.add_argument("calibration", type=Path)
    execute.add_argument("receipt_sha256")
    execute.add_argument("output", type=Path)
    execute.add_argument("--reverse", action="store_true")
    args = parser.parse_args()
    if args.action == "prepare":
        prepare(args.base.resolve(), args.cli.resolve(), args.output.resolve())
    else:
        run(args.base, args.calibration, args.receipt_sha256, args.output, args.reverse)
