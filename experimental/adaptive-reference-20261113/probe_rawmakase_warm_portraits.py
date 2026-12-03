"""Render a fixed public Warm preset, then compare actual two-image exports."""

from argparse import ArgumentParser
import json
import os
from pathlib import Path
import subprocess
from time import monotonic

import numpy as np
from PIL import Image
import torch

from probe_commons_authored_portrait_replay import admit, pixels
from probe_gros_local_editor_channel import serving
from probe_lutbench_shared_look_coverage import get_areas, measure
from probe_target_mirror_chroma import digest, json_to, panel, save
from probe_warmth_development_workbench import (
    CHECKPOINT, STABLE_SHA, STRENGTH, Case, Picture, export_cases, read_export,
    record_routes, research13, stable,
)
from spatial_render import finish_spatial


SHOTS = {"a0008": "a0008-WP_CRW_3959.dng", "a0013": "a0013-MB_20030906_001.dng",
         "a0033": "a0033-KE_-2590.dng"}
PHASES = ("off", "on")
PROTOCOL = Path(__file__).with_name("rawmakase-warm-portrait-protocol.md")
PRESET_BLOB = "10ff005f83ed4b4fe6269053b83e78d934abcfd6"


def prepare(source, executable, output):
    from hashlib import sha1

    output.mkdir()
    preset = source / "Warm.xmp"
    blob = preset.read_bytes()
    fingerprint = sha1(f"blob {len(blob)}\0".encode() + blob).hexdigest()
    if fingerprint != PRESET_BLOB:
        raise ValueError("Expected unmodified release Warm.xmp")
    sources = json.loads((source / "dng-sources.json").read_text(encoding="utf-8-sig"))
    materials = {row["file"]: row for row in sources}
    if materials.keys() != set(SHOTS.values()):
        raise ValueError("Changed source cohort")
    environment = {**os.environ, "RAWMAKASE_DATA_DIR": str((output / "app-data").resolve())}
    receipts = {}
    for name, filename in SHOTS.items():
        raw = source / filename
        row = materials[filename]
        if raw.stat().st_size != row["bytes"] or digest(raw) != row["sha256"]:
            raise ValueError(f"Changed publisher DNG: {filename}")
        rendered = {}
        for phase in PHASES:
            png = output / f"{name}-{phase}.png"
            command = [str(executable), "render", str(raw), str(png), "--max-edge", "1024", "--color-space", "srgb"]
            if phase == "on":
                command.extend(("--xmp", str(preset)))
            completed = subprocess.run(command, env=environment, capture_output=True, text=True,
                                       encoding="utf-8", errors="replace", timeout=60,
                                       creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0), check=False)
            (output / f"{name}-{phase}.log").write_text(completed.stdout + completed.stderr, encoding="utf-8")
            completed.check_returncode()
            with Image.open(png) as image:
                if image.mode != "RGB" or image.format != "PNG" or max(image.size) != 1024:
                    raise ValueError(f"Unexpected RawMakase output {png.name}")
                rendered[phase] = {"sha256": digest(png), "size": list(image.size),
                                   "icc": bool(image.info.get("icc_profile"))}
        source_png, edited_png = (pixels(Picture(output / f"{name}-{phase}.png", rendered[phase]["sha256"]))
                                  for phase in PHASES)
        metrics, admitted = admit(source_png, edited_png)
        receipts[name] = {"input": row, "images": rendered, "alignment": metrics,
                          "admitted": admitted and not np.array_equal(source_png, edited_png)}
        print(name, receipts[name]["images"], receipts[name]["admitted"], flush=True)
    json_to(output / "sources.json", {"preset_git_blob": PRESET_BLOB, "preset_sha256": digest(preset),
                                      "renderer_sha256": digest(executable), "exports": receipts})


def areas_for(original, bounds):
    areas = get_areas("other", original)
    for name, rectangles in bounds.items():
        region = np.zeros(original.shape[:2], bool)
        for x0, y0, x1, y1 in rectangles:
            if not (0 <= x0 < x1 <= original.shape[1] and 0 <= y0 < y1 <= original.shape[0]):
                raise ValueError(f"Invalid bounds for {name}")
            region[y0:y1, x0:x1] = True
        areas[name] = region
    return areas


def fit_cases(pictures):
    cases = {}
    for name, photos in pictures.items():
        references = {f"{other}-{phase}": images[phase] for other, images in pictures.items()
                      if name != other for phase in PHASES}
        cases[name] = Case(photos["off"], references, {})
    return cases


def imported_exports(root, cases):
    results = {}
    for version, factory in (("stable", stable), ("13", research13)):
        folder = root / version
        with serving(factory(folder)) as server:
            receipt = export_cases(server, folder, cases)
        record_routes(folder, receipt)
        results[version] = receipt
    return results


def compare_frames(root, name, case, original, expected, areas, receipts):
    results, boards = {}, {}
    for version, receipt in receipts.items():
        sha = case.target.sha256
        file = root / version / f"identity-{sha}.png"
        np.testing.assert_array_equal(read_export(file, receipt["identities"][sha], original.shape), original)
    for label, picture in case.references.items():
        is_edited = label.endswith("-on")
        truth = expected if is_edited else original
        arms = {version: read_export(root / version / "cases" / name / f"{label}.png",
                                     receipts[version]["outputs"][name][label]["output"], original.shape)
                for version in receipts}
        arms["half"] = finish_spatial(original, arms["13"], .5)
        arms["original"] = original
        values = {version: {region: measure(frame, original, truth, mask) for region, mask in areas.items()}
                  for version, frame in arms.items()}
        passed = {version: all(row["available"] and row["mae"] <= 3 and (
            row["projection"] is None or .75 <= row["projection"] <= 1.25
        ) for row in rows.values()) for version, rows in values.items()}
        name_key = f"{name}-from-{label}"
        results[name_key] = {"scores": values, "passes": passed,
                             "half_sha256": save(root / f"{name_key}-half.png", arms["half"])}
        if is_edited:
            boards[name_key] = {"original": original, "reference": pixels(picture), "1.3": arms["stable"],
                                "13": arms["13"], "expected": truth}
    return results, boards


def run(prepared, regions, output, reverse):
    started = monotonic()
    torch.set_num_threads(4)
    source = json.loads((prepared / "sources.json").read_bytes())
    bounds = json.loads(regions.read_bytes())
    valid = [name for name in SHOTS if source["exports"][name]["admitted"]]
    if len(valid) < 2 or bounds.keys() != set(valid):
        raise ValueError("Need two admitted portraits and frozen regions")
    if reverse:
        valid.reverse()
    pictures = {name: {phase: Picture(prepared / f"{name}-{phase}.png",
                                     source["exports"][name]["images"][phase]["sha256"])
                       for phase in PHASES} for name in valid}
    cases = fit_cases(pictures)
    output.mkdir()
    receipts = imported_exports(output, cases)
    json_to(output / "exports.json", receipts)
    results, boards, registered = {}, {}, {}
    for name, case in cases.items():
        original = pixels(case.target)
        expected = finish_spatial(original, pixels(pictures[name]["on"]), STRENGTH)
        areas = areas_for(original, bounds[name])
        rows, images = compare_frames(output, name, case, original, expected, areas, receipts)
        results.update(rows)
        boards.update(images)
        registered[name] = {"pixels": {label: int(mask.sum()) for label, mask in areas.items()},
                            "expected_sha256": save(output / f"{name}-expected.png", expected),
                            "same_image": True}
    if monotonic() - started > 240:
        raise TimeoutError("Warm portrait comparison exceeded its machine budget")
    board = panel(output / "compare.png", dict(sorted(boards.items())))
    json_to(output / "results.json", {"inputs": source, "protocol": digest(PROTOCOL), "regions": bounds,
                                      "reference_strength": STRENGTH, "stable": STABLE_SHA, "checkpoint": CHECKPOINT,
                                      "registered": dict(sorted(registered.items())), "panel_sha256": board,
                                      "cases": dict(sorted(results.items()))})
    print(f"{len(results)} comparisons, elapsed {monotonic() - started:.2f}s", flush=True)


if __name__ == "__main__":
    cli = ArgumentParser(description=__doc__)
    actions = cli.add_subparsers(dest="action", required=True)
    prep = actions.add_parser("prepare")
    prep.add_argument("source", type=Path)
    prep.add_argument("executable", type=Path)
    prep.add_argument("output", type=Path)
    execute = actions.add_parser("run")
    execute.add_argument("prepared", type=Path)
    execute.add_argument("regions", type=Path)
    execute.add_argument("output", type=Path)
    execute.add_argument("--reverse", action="store_true")
    args = cli.parse_args()
    if args.action == "prepare":
        prepare(args.source.resolve(), args.executable.resolve(), args.output.resolve())
    else:
        run(args.prepared, args.regions, args.output, args.reverse)
