"""Test a single prescribed scene-linear profile and exposure bridge on publication JPEGs."""

from argparse import ArgumentParser
from pathlib import Path
import json
import subprocess
from time import monotonic

import numpy as np
from PIL import Image

from probe_agx_authored_highlights import PAIR, STRENGTH, acceptable, canonical_json, masks, measure
from probe_target_mirror_chroma import digest, panel
from spatial_render import finish_spatial


REVISION = "6e89900f0dd1001a522e683f0fbad5487f45db26"
WORKBENCH_SHA = "8d32f3bf2c37de8f3d3aa1a29ead802ab60524534727d1c08b1beb4bebcee91e"
EXPOSURES = tuple(value / 8 for value in range(-16, 17))
WRAPPER = Path(__file__).with_name("render_ketchunnaise_rgb.mjs")
SPEC = Path(__file__).with_name("agx-known-profile-bridge-protocol.md")


def verify_profile(source):
    receipt = json.loads((source / "intake.json").read_bytes())
    if receipt["commit"] != REVISION or receipt["license"] != "0BSD":
        raise ValueError("Unexpected author renderer identity")
    names = {"LICENSE", "README.md", "package.json", "src/main.ts", "src/render.ts",
             "src/lib/config.ts", "src/lib/sample.ts", "src/lib/xyz.ts", "src/encoders/rt-clut.ts"}
    if receipt["files"].keys() != names:
        raise ValueError("Unexpected author renderer source set")
    for name, row in receipt["files"].items():
        if digest(source / name) != row["sha256"] or (source / name).stat().st_size != row["bytes"]:
            raise ValueError(f"Changed author source: {name}")
    return receipt


def render(source, original, exposures):
    args = ["node", str(WRAPPER), str(source.resolve()), ",".join(str(ev) for ev in exposures)]
    result = subprocess.run(args, input=original.tobytes(), capture_output=True, check=False, timeout=40)
    if result.returncode:
        raise RuntimeError(result.stderr.decode(errors="replace"))
    if len(result.stdout) != len(exposures) * original.size:
        raise ValueError("Incomplete native render")
    return np.frombuffer(result.stdout, np.uint8).reshape((len(exposures), *original.shape))


def rgb(path, expected=None):
    if expected is not None and digest(path) != expected:
        raise ValueError(f"Changed frozen workbench output: {path.name}")
    with Image.open(path) as photo:
        if photo.mode != "RGB":
            raise ValueError(f"Expected native RGB image: {path.name}")
        return np.asarray(photo)


def decorate(frame, original, expected, regions):
    return {name: measure(frame, original, expected, mask) for name, mask in regions.items()}


def fit(source, before, truth, photograph):
    row, col = np.indices(before.shape[:2], sparse=True)
    training = ((row // 16 + col // 16) % 2 == 0)
    pool = np.flatnonzero(training)
    selected = pool[np.linspace(0, len(pool) - 1, min(len(pool), 8192), dtype=np.int64)]
    colors, desired = [image.reshape(-1, 3)[selected] for image in (before, truth)]
    grades = render(source, colors, EXPOSURES)
    scores = [np.abs(np.subtract(finish_spatial(colors[None], frame[None], STRENGTH)[0],
                                 desired, dtype=np.int16)).mean()
              for frame in grades]
    winner = min(range(len(scores)), key=lambda i: (scores[i], abs(EXPOSURES[i]), EXPOSURES[i]))
    exposure = EXPOSURES[winner]
    ref = finish_spatial(before, render(source, before, (exposure,))[0], STRENGTH)
    reserved = {name: mask & ~training for name, mask in masks(photograph, before.shape).items()}
    validation = decorate(ref, before, truth, reserved)
    return exposure, {
        "ev": exposure, "training_pixels": len(selected), "training_mae_curve": dict(zip(EXPOSURES, scores)),
        "reference_validation": validation,
        "bridge_admitted": all(validation[zone]["available"] and validation[zone]["mae"] <= 3
                               for zone in ("whole", "highlight")),
    }


def run(source, archived, output, reverse):
    started = monotonic()
    receipt = verify_profile(source)
    checked = archived / "results.json"
    if digest(checked) != WORKBENCH_SHA:
        raise ValueError("Original exported baseline changed")
    prior = json.loads(checked.read_bytes())
    output.mkdir()
    cases, figures = {}, {}
    names = tuple(PAIR)
    for target in reversed(names) if reverse else names:
        donor = PAIR[target]
        photos = {}
        for name in (donor, target):
            photos[name] = {role: rgb(archived / "inputs" / f"{name}-{role}.png",
                                      prior["input_sha256"][name][role])
                            for role in ("before", "after")}
        ref = photos[donor]["before"]
        ref_truth = finish_spatial(ref, photos[donor]["after"], STRENGTH)
        exposure, fit_data = fit(source, ref, ref_truth, donor)
        original = photos[target]["before"]
        expected = finish_spatial(original, photos[target]["after"], STRENGTH)
        zones = masks(target, original.shape)
        source_grade = render(source, original, (0, exposure))
        case = output / target
        case.mkdir()
        images = {}
        results = {}
        for label, transformed in zip(("known-profile", "reference-calibrated"), source_grade, strict=True):
            picture = finish_spatial(original, transformed, STRENGTH)
            filename = case / f"{label}.png"
            Image.fromarray(picture).save(filename)
            images[label] = picture
            scores = decorate(picture, original, expected, zones)
            results[label] = {"output_sha256": digest(filename), "scores": scores,
                              "target_pass": acceptable(scores, check_projection=True),
                              "eligible": fit_data["bridge_admitted"] and acceptable(scores, check_projection=True)}
        previous = {key: prior["directions"][target]["scores"][key]["on"] for key in ("13", "replay")}
        replay = rgb(archived / target / "replay-on.png")
        figures[target] = {"original": original, "author": expected, "old cubic": replay, **images}
        cases[target] = {"reference": donor, "fit": fit_data, "candidate": results, "previous": previous}

    board = panel(output / "comparison.png", {name: figures[name] for name in names})
    canonical_json(output / "results.json", {"cases": cases, "source": receipt, "baseline": WORKBENCH_SHA,
                                             "protocol_sha256": digest(SPEC), "board_sha256": board,
                                             "strength": STRENGTH})
    print(f"{len(cases)} cases in {monotonic() - started:.2f}s", flush=True)


if __name__ == "__main__":
    parser = ArgumentParser(description=__doc__)
    parser.add_argument("source", type=Path)
    parser.add_argument("archived", type=Path)
    parser.add_argument("output", type=Path)
    parser.add_argument("--reverse", action="store_true")
    args = parser.parse_args()
    run(args.source, args.archived, args.output, args.reverse)
