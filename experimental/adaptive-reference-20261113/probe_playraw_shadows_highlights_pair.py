"""Prepare matching RAW controls for a published shadows/highlights adjustment."""

from argparse import ArgumentParser
from hashlib import sha1
import json
import os
from pathlib import Path

import numpy as np
import torch

from probe_commons_authored_portrait_replay import admit, pixels, replay
from probe_lutbench_shared_look_coverage import measure
from probe_rawmakase_warm_portraits import areas_for, compare_frames, fit_cases, imported_exports
from probe_rawtherapee_portrait_cross import managed, section
from probe_rawtherapee_portrait_toning import CLI_HASH
from probe_signature_portrait_opposed_grades import passed_image
from probe_target_mirror_chroma import digest, json_to, panel, save
from probe_warmth_development_workbench import CHECKPOINT, STABLE_SHA, STRENGTH, Picture
from render_rawtherapee_sky_pair import check, disabled, render
from spatial_render import finish_spatial


FILES = {
    "wedding": ("wedding-origin.cr3", 23113662, "eb21d988431b037993ec49bcdd9aa0f6302355df"),
    "hill": ("hill-origin.cr2", 21853026, "008de84a1c44360df89fd4ecad35f22f83cf2a5d"),
}
TONE = b"Shadows & Highlights"
RESIZE = b"[Resize]\nEnabled=true\nAppliesTo=Full image\nMethod=Lanczos\nDataSpecified=3\nWidth=1024\nHeight=1024\nAllowUpscaling=false\n"


def prepare(source, cli, output, reverse):
    check(cli, CLI_HASH)
    profile = source / "sunhillow.pp3"
    author = profile.read_bytes()
    block = section(author, TONE)
    settings = b"Highlights=20\nHighlightTonalWidth=70\nShadows=20\nShadowTonalWidth=20\nRadius=40\nLab=false"
    if settings not in block.replace(b"\r\n", b"\n"):
        raise ValueError("Unexpected author adjustment")
    on = b"\n".join((section(author, b"Version"), block, RESIZE))
    profiles = {"off": disabled(on, section=TONE), "on": on}
    output.mkdir()
    env = dict(os.environ, RT_SETTINGS=str(output / "settings"), RT_CACHE=str(output / "cache"), OMP_NUM_THREADS="1")
    results = {}
    for name, (filename, size, expected_sha1) in list(FILES.items())[::(-1 if reverse else 1)]:
        raw = source / filename
        data = raw.read_bytes()
        if len(data) != size or sha1(data).hexdigest() != expected_sha1:
            raise ValueError(f"Unexpected photography source: {raw.name}")
        frames = {}
        for phase, contents in profiles.items():
            native = output / f"{name}-{phase}-native.png"
            sidecar = native.with_suffix(".pp3")
            sidecar.write_bytes(contents)
            render(cli, raw, sidecar, native, env)
            frame = managed(native)
            if max(frame.shape[:2]) != 1024:
                raise ValueError("RawTherapee used an unintended output size")
            frames[phase] = frame
        alignment, admitted = admit(frames["off"], frames["on"])
        images = {phase: save(output / f"{name}-{phase}.png", frame) for phase, frame in frames.items()}
        results[name] = {"source_sha256": digest(raw), "images": images, "alignment": alignment,
                         "admitted": admitted and not np.array_equal(frames["off"], frames["on"])}
    json_to(output / "inputs.json", {"profile_sha256": digest(profile), "renderer_sha256": CLI_HASH,
                                    "cases": dict(sorted(results.items()))})


def run(prepared, areas_path, output, reverse):
    torch.set_num_threads(4)
    manifest = json.loads((prepared / "inputs.json").read_bytes())
    areas = json.loads(areas_path.read_bytes())
    subjects = list(FILES)[::(-1 if reverse else 1)]
    if set(areas) != set(subjects) or not all(manifest["cases"][n]["admitted"] for n in subjects):
        raise ValueError("Missing frozen regions or aligned reference pair")
    pictures = {n: {phase: Picture(prepared / f"{n}-{phase}.png", identity)
                    for phase, identity in manifest["cases"][n]["images"].items()} for n in subjects}
    cases = fit_cases(pictures)
    output.mkdir()
    receipts = imported_exports(output, cases)
    json_to(output / "exports.json", receipts)
    results, comparisons = {}, {}
    for name, case in cases.items():
        other = next(n for n in subjects if n != name)
        original = pixels(case.target)
        expected = finish_spatial(original, pixels(pictures[name]["on"]), STRENGTH)
        masks = areas_for(original, areas[name])
        rows, boards = compare_frames(output, name, case, original, expected, masks, receipts)
        fitted, fit = replay(pixels(pictures[other]["off"]), pixels(pictures[other]["on"]), original)
        key = f"{name}-from-{other}-on"
        rows[key]["known_pair"] = {"fit": fit}
        if fitted is not None:
            scores = {zone: measure(fitted, original, expected, mask) for zone, mask in masks.items()}
            rows[key]["known_pair"].update(scores=scores, passed=passed_image(scores),
                                           sha256=save(output / f"{key}-paired.png", fitted))
        save(output / f"{name}-expected.png", expected)
        results.update(rows)
        comparisons.update(boards)
    board = panel(output / "compare.png", dict(sorted(comparisons.items())))
    json_to(output / "evidence.json", {"inputs": manifest, "regions_sha256": digest(areas_path),
                                     "versions": {"stable": STABLE_SHA, "13": CHECKPOINT}, "strength": STRENGTH,
                                     "board_sha256": board, "cases": dict(sorted(results.items()))})


if __name__ == "__main__":
    cli = ArgumentParser(description=__doc__)
    actions = cli.add_subparsers(dest="action", required=True)
    prep = actions.add_parser("prepare")
    prep.add_argument("source", type=Path)
    prep.add_argument("cli", type=Path)
    prep.add_argument("output", type=Path)
    execute = actions.add_parser("run")
    execute.add_argument("prepared", type=Path)
    execute.add_argument("regions", type=Path)
    execute.add_argument("output", type=Path)
    prep.add_argument("--reverse", action="store_true")
    execute.add_argument("--reverse", action="store_true")
    args = cli.parse_args()
    if args.action == "prepare":
        prepare(args.source.resolve(), args.cli.resolve(), args.output.resolve(), args.reverse)
    else:
        run(args.prepared, args.regions, args.output, args.reverse)
