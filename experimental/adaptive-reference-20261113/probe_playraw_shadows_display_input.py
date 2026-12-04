"""Compare a known RAW adjustment with full-size sRGB8 and sRGB16 replay."""

from argparse import ArgumentParser
from io import BytesIO
import os
from pathlib import Path

import cv2
import numpy as np
from PIL import Image, ImageCms

from probe_lutbench_shared_look_coverage import measure
from probe_playraw_neighborhood_tone_readout import ARCHIVED, PP3, PREPARED
from probe_playraw_neighborhood_tone_replay import BASELINE_SHA, INPUT_SHA, REGIONS, read_record
from probe_playraw_shadows_highlights_pair import FILES
from probe_rawmakase_warm_portraits import areas_for
from probe_rawtherapee_portrait_cross import managed
from probe_rawtherapee_portrait_toning import CLI_HASH
from probe_signature_portrait_opposed_grades import passed_image
from probe_target_mirror_chroma import checked_rgb, json_to, panel, save
from probe_warmth_development_workbench import STRENGTH
from render_rawtherapee_sky_pair import check, disabled, render
from spatial_render import finish_spatial


def prepare_srgb(native16, native8):
    raw = cv2.imdecode(np.fromfile(native16, dtype=np.uint8), cv2.IMREAD_UNCHANGED)
    with Image.open(native16) as image:
        profile = image.info["icc_profile"]
        color = ImageCms.getProfileDescription(ImageCms.ImageCmsProfile(BytesIO(profile))).strip()
        if "srgb" not in color.lower() or image.getexif().get(274, 1) not in (None, 1):
            raise ValueError(f"Expected native sRGB oriented pixels: {native16.name}")
        if raw.dtype != np.uint16 or raw.shape != (image.height, image.width, 3):
            raise ValueError(f"Expected 16-bit RGB: {native16.name}")
    rounded = ((raw[..., ::-1].astype(np.uint32) + 128) // 257).astype(np.uint8)
    Image.fromarray(rounded).save(native8, icc_profile=profile)
    return {"width": raw.shape[1], "height": raw.shape[0], "profile": color}


def report_frame(frame, original, expected, areas):
    readings = {area: measure(frame, original, expected, mask) for area, mask in areas.items()}
    return {"passed": passed_image(readings), "regions": readings}


def run(base, cli, output, reverse):
    prepared = base / PREPARED
    sources = read_record(prepared / "inputs.json", INPUT_SHA)
    prior = read_record(base / ARCHIVED / "evidence.json", BASELINE_SHA)
    boxes = read_record(REGIONS, prior["regions_sha256"])
    check(cli, CLI_HASH)
    profiles = {phase: prepared / f"wedding-{phase}-native.pp3" for phase in PP3}
    for phase, path in profiles.items():
        check(path, PP3[phase])
    output.mkdir()
    full_profile = output / "full-size.pp3"
    full_profile.write_bytes(disabled(profiles["off"].read_bytes(), section=b"Resize"))
    env = dict(os.environ, RT_SETTINGS=str(output / "settings"), RT_CACHE=str(output / "cache"), OMP_NUM_THREADS="1")
    cases, strips = {}, {}
    for name, (filename, _, _) in list(FILES.items())[::(-1 if reverse else 1)]:
        source = base / "playraw-wedding-profile-20261204-a" / filename
        check(source, sources["cases"][name]["source_sha256"])
        original, edited = (checked_rgb(prepared / f"{name}-{phase}.png", sources["cases"][name]["images"][phase])
                            for phase in PP3)
        truth = finish_spatial(original, edited, STRENGTH)
        areas = areas_for(original, boxes[name])
        native16, native8 = (output / f"{name}-full-{bits}.png" for bits in (16, 8))
        render(cli, source, full_profile, native16, env, depth=16)
        metadata = prepare_srgb(native16, native8)
        comparison = {"RAW off": original, "RAW on": truth}
        results = {}
        for label, image in (("srgb16", native16), ("srgb8", native8)):
            outputs, hashes = {}, {}
            for phase, profile in profiles.items():
                native_path = output / f"{name}-{label}-{phase}-native.png"
                render(cli, image, profile, native_path, env)
                outputs[phase] = managed(native_path)
                hashes[phase] = save(output / f"{name}-{label}-{phase}.png", outputs[phase])
            off, on = outputs["off"], outputs["on"]
            off_score = report_frame(off, original, original, areas)
            off_ok = all(row["available"] and row["mae"] <= 1 for row in off_score["regions"].values())
            direct = finish_spatial(original, on, STRENGTH)
            changed = np.clip(original.astype(np.int16) + on.astype(np.int16) - off, 0, 255).astype(np.uint8)
            normalized = finish_spatial(original, changed, STRENGTH)
            results[label] = {"off": off_score, "off_within_one_code": off_ok,
                              "direct": report_frame(direct, original, truth, areas),
                              "baseline_matched": report_frame(normalized, original, truth, areas),
                              "raw_cli_hashes": hashes,
                              "direct_sha256": save(output / f"{name}-{label}-direct.png", direct),
                              "normalized_sha256": save(output / f"{name}-{label}-normalized.png", normalized)}
            comparison[label] = direct
            if label == "srgb8":
                comparison["srgb8 matched"] = normalized
        strips[name] = comparison
        cases[name] = {"display_input": metadata, "results": results}
    board_sha = panel(output / "compare.png", dict(sorted(strips.items())))
    json_to(output / "evidence.json", {"source": INPUT_SHA, "profiles": PP3, "strength": STRENGTH,
                                     "cases": dict(sorted(cases.items())), "board_sha256": board_sha})
    for name, case in sorted(cases.items()):
        print(name, {format_: (data["off_within_one_code"], data["direct"]["passed"], data["baseline_matched"]["passed"])
                     for format_, data in case["results"].items()}, flush=True)


if __name__ == "__main__":
    parser = ArgumentParser(description=__doc__)
    parser.add_argument("base", type=Path)
    parser.add_argument("cli", type=Path)
    parser.add_argument("output", type=Path)
    parser.add_argument("--reverse", action="store_true")
    args = parser.parse_args()
    run(args.base.resolve(), args.cli.resolve(), args.output.resolve(), args.reverse)
