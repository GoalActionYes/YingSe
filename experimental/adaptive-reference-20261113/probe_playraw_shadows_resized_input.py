"""Check known shadows and highlights replay after resizing and JPEG encoding."""

from argparse import ArgumentParser
import os
from pathlib import Path
import re

import numpy as np
from PIL import Image

from probe_playraw_neighborhood_tone_readout import ARCHIVED, PP3, PREPARED
from probe_playraw_neighborhood_tone_replay import BASELINE_SHA, INPUT_SHA, REGIONS, read_record
from probe_playraw_shadows_display_input import report_frame
from probe_playraw_shadows_highlights_pair import FILES
from probe_rawmakase_warm_portraits import areas_for
from probe_rawtherapee_portrait_cross import managed
from probe_rawtherapee_portrait_toning import CLI_HASH
from probe_target_mirror_chroma import checked_rgb, digest, json_to, panel, save
from probe_warmth_development_workbench import STRENGTH
from render_rawtherapee_sky_pair import check, disabled, render
from spatial_render import finish_spatial


DISPLAY = "playraw-shadows-display-20261204-a"
DISPLAY_SHA = "acf8cb070a9ae91b6d0c1b817d805d37da5163efbe97c348f074d7e5c7203be9"
FULL_INPUTS = {
    "wedding": "8bc4c676fa5e6d35b8c68f4d04edb495c72719e185e4b69e480caa22c0f40a33",
    "hill": "d7a63af312702140f46ffc63176933067300e3e5ba11fce88ca701126a153fca",
}


def write_profile(path, data, radius):
    pattern = rb"(?m)^Radius=40(?=\r?$)"
    updated, hits = re.subn(pattern, f"Radius={radius}".encode(), data)
    if hits != 1:
        raise ValueError("Expected one native shadows and highlights radius")
    path.write_bytes(updated)
    return path


def evaluate(cli, output, env, stem, image, off_profile, on_profiles, original, expected, areas):
    off_path = output / f"{stem}-off-native.png"
    render(cli, image, off_profile, off_path, env)
    image_rgb = managed(image)
    off = managed(off_path)
    off_score = report_frame(off, original, original, areas)
    off_ok = all(row["available"] and row["mae"] <= 1 for row in off_score["regions"].values())
    scores, frames = {}, {}
    for arm, profile in on_profiles.items():
        native = output / f"{stem}-{arm}-native.png"
        render(cli, image, profile, native, env)
        on = managed(native)
        frame = finish_spatial(image_rgb, on, STRENGTH)
        changes = original.astype(np.int16) + on.astype(np.int16) - off
        matched = finish_spatial(original, np.clip(changes, 0, 255).astype(np.uint8), STRENGTH)
        direct_score = report_frame(frame, original, expected, areas)
        scores[arm] = {
            "direct": direct_score,
            "matched": report_frame(matched, original, expected, areas),
            "full_pass": off_ok and direct_score["passed"],
            "direct_sha256": save(output / f"{stem}-{arm}-direct.png", frame),
            "matched_sha256": save(output / f"{stem}-{arm}-matched.png", matched),
        }
        frames[arm] = frame
    return {
        "off": off_score, "off_within_one_code": off_ok, "off_sha256": save(output / f"{stem}-off.png", off),
        "input_sha256": digest(image), "arms": scores,
    }, frames


def run(base, cli, output, reverse):
    prepared = base / PREPARED
    display = base / DISPLAY
    native_record = read_record(display / "evidence.json", DISPLAY_SHA)
    sources = read_record(prepared / "inputs.json", INPUT_SHA)
    prior = read_record(base / ARCHIVED / "evidence.json", BASELINE_SHA)
    boxes = read_record(REGIONS, prior["regions_sha256"])
    check(cli, CLI_HASH)
    source_profiles = {phase: check(prepared / f"wedding-{phase}-native.pp3", PP3[phase]) for phase in PP3}
    output.mkdir()
    env = dict(os.environ, RT_SETTINGS=str(output / "settings"), RT_CACHE=str(output / "cache"), OMP_NUM_THREADS="1")
    without_resize = {phase: disabled(data, section=b"Resize") for phase, data in source_profiles.items()}
    off_profile = output / "off.pp3"
    off_profile.write_bytes(without_resize["off"])
    cases, strips = {}, {}
    for name in list(FILES)[::(-1 if reverse else 1)]:
        native_source = display / f"{name}-full-8.png"
        check(native_source, FULL_INPUTS[name])
        original, edited = (checked_rgb(prepared / f"{name}-{phase}.png", sources["cases"][name]["images"][phase])
                            for phase in PP3)
        truth = finish_spatial(original, edited, STRENGTH)
        areas = areas_for(original, boxes[name])
        with Image.open(native_source) as image:
            radius = round(40 * 1024 / max(image.size))
        profiles = {arm: write_profile(output / f"{name}-{arm}.pp3", without_resize["on"], value)
                    for arm, value in (("fixed", 40), ("scaled", radius))}
        resized_png = output / f"{name}-input.png"
        render(cli, native_source, prepared / "wedding-off-native.pp3", resized_png, env)
        resized_jpeg = output / f"{name}-input.jpg"
        with Image.open(resized_png) as image:
            if image.size != original.shape[1::-1]:
                raise ValueError(f"Unexpected geometry for {name}")
            image.save(resized_jpeg, quality=85, subsampling="4:2:0", icc_profile=image.info["icc_profile"])
        native = checked_rgb(display / f"{name}-srgb8-direct.png",
                             native_record["cases"][name]["results"]["srgb8"]["direct_sha256"])
        cases[name] = {"scaled_radius": radius, "inputs": {}}
        for format_, image in (("png", resized_png), ("jpeg", resized_jpeg)):
            scores, frames = evaluate(cli, output, env, f"{name}-{format_}", image, off_profile, profiles,
                                      original, truth, areas)
            cases[name]["inputs"][format_] = scores
            strips[name, format_] = {"RAW off": original, "RAW on": truth, "full PNG": native, **frames}
    board_rows = {f"{name} {format_}": strips[name, format_] for name in sorted(cases) for format_ in ("png", "jpeg")}
    board_sha = panel(output / "compare.png", board_rows)
    json_to(output / "evidence.json", {"native_receipt": DISPLAY_SHA, "full_inputs": FULL_INPUTS,
                                     "strength": STRENGTH, "cases": dict(sorted(cases.items())), "board_sha256": board_sha})
    for name, case in sorted(cases.items()):
        for format_, scores in case["inputs"].items():
            print(name, format_, scores["off_within_one_code"],
                  {arm: (row["full_pass"], row["matched"]["passed"]) for arm, row in scores["arms"].items()}, flush=True)


if __name__ == "__main__":
    parser = ArgumentParser(description=__doc__)
    parser.add_argument("base", type=Path)
    parser.add_argument("cli", type=Path)
    parser.add_argument("output", type=Path)
    parser.add_argument("--reverse", action="store_true")
    args = parser.parse_args()
    run(args.base.resolve(), args.cli.resolve(), args.output.resolve(), args.reverse)
