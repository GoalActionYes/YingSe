"""Measure whether two authored looks sharing a film name are interchangeable."""
from argparse import ArgumentParser
from collections import Counter
import json
from pathlib import Path
from shutil import copyfile
from zipfile import ZipFile

import cv2
import numpy as np
import torch

from probe_commons_authored_portrait_replay import admit, pixels
from probe_darktable_embedded_history_replay import CLI_SHAS, pixels as native_pixels
from probe_leniwiec_film_stock import insert_style, render
from probe_lutbench_shared_look_coverage import measure
from probe_pixls_creator_gold200 import REGIONS, SUBJECTS, PHASES
from probe_rawmakase_warm_portraits import areas_for, compare_frames, imported_exports, fit_cases
from probe_target_mirror_chroma import digest, panel, save
from probe_warmth_development_workbench import CHECKPOINT, STABLE_SHA, STRENGTH, Picture
from spatial_render import finish_spatial


STYLE_NAME = "The Grain Archive | Color | Kodak Gold 200"
OPERATIONS = Counter(primaries=1, colorbalancergb=1, colorequal=1, tonecurve=1, grain=1)
INTAKE = {
    "home.ARW": "dd5c2d43dda3aca84db1420e9ad403904d737e498e45da6f7904487d45839044",
    "statue.NEF": "3b86ca1cb99687a76266010619ec9d21a945ffc0551ef550f9e74ac3396f8e77",
    "preset.zip": "ae6ec03a67e2865925e27beabb087c3f96a33ae58ac89bb9addb69db552c5002",
    "sources.json": "956b5447ca88b8c26c79b67de32593dee1c1062405b67b3424995ecebb9b1ede",
}
STYLE_SHA = "e07ccc7508047f97d7813d220e264d6c9cda02ff5d7a2c4bc2ed3916377be85b"
FILE_FOR = {"home": "home.ARW", "statue": "statue.NEF"}
CONTROL_ZONES = ("whole", "cheek_left", "cheek_right", "light_material")


def verify(path, checksum):
    if digest(path) != checksum:
        raise ValueError(f"Frozen input changed: {path}")


def native_comparisons(base, cli, folder, order):
    folder.mkdir()
    for name in ("config", "cache", "temp"):
        (folder / name).mkdir()
    archive = base / "film-name-grain-source-20261206/preset.zip"
    verify(archive, INTAKE["preset.zip"])
    style = folder / "author-local.dtstyle"
    with ZipFile(archive) as source:
        member, = (key for key in source.namelist() if key.endswith("Kodak Gold 200.dtstyle"))
        style.write_bytes(source.read(member))
    verify(style, STYLE_SHA)
    originals = base / "pixls-creator-gold200-source-a"
    records = {}
    for name in order:
        file = FILE_FOR[name]
        verify(originals / file, INTAKE[file])
        copyfile(originals / file, folder / file)
        records[name] = {"off": render(cli, folder / file, folder, f"{name}-off")}
    insert_style(folder / "config/data.db", style, name=STYLE_NAME, operations=OPERATIONS)
    for name in order:
        records[name]["on"] = render(cli, folder / FILE_FOR[name], folder, f"{name}-on", styled=True,
                                     name=STYLE_NAME, required_operations=OPERATIONS)
    return records


def style_distance(dark, negs, masks):
    scores = {}
    for region in CONTROL_ZONES:
        if region not in masks:
            continue
        zone = masks[region]
        dark_direction = measure(negs["on"], dark["off"], dark["on"], zone, negs["off"])
        negs_direction = measure(dark["on"], negs["off"], negs["on"], zone, dark["off"])
        directions = {"as_darktable": dark_direction, "as_negs": negs_direction}
        available = all(row["available"] and row["expected_change"] >= 2 for row in directions.values())
        passed = all(row["mae"] <= 3 and .75 <= row["projection"] <= 1.25
                     for row in directions.values()) if available else None
        scores[region] = {"directions": directions, "passed": passed}
    return scores


def run(base, output, reverse):
    torch.set_num_threads(4)
    cv2.setNumThreads(1)
    order = SUBJECTS[::-1] if reverse else SUBJECTS
    cli = base / "darktable-562-author-runtime/unpacked/app/bin/darktable-cli.exe"
    verify(cli, CLI_SHAS["5.6.2"])
    before = base / "pixls-creator-gold200-prepared-a"
    verify(before / "sources.json", INTAKE["sources.json"])
    manifest = json.loads((before / "sources.json").read_bytes())["photos"]
    bounds = json.loads(REGIONS.read_bytes())
    output.mkdir()
    native = output / "native"
    records = native_comparisons(base, cli, native, order)
    shots, compatibility, strips = {}, {}, {}
    for name in order:
        sources = {phase: pixels(Picture(before / "a" / f"{name}-{phase}.png",
                                         manifest[name]["pngs"]["a"][phase])) for phase in PHASES}
        size = sources["off"].shape[1::-1]
        dark = {phase: native_pixels(native / f"{name}-{phase}.png", size) for phase in PHASES}
        geometry, valid = admit(dark["off"], dark["on"])
        if not valid or np.array_equal(dark["off"], dark["on"]):
            raise ValueError(f"Native registration or style failed: {name} {geometry}")
        joint_geometry, common = admit(sources["off"], dark["off"])
        records[name].update(within=geometry, cross=joint_geometry, same_coordinates=common)
        shots[name] = {}
        for phase, frame in dark.items():
            path = output / f"{name}-{phase}.png"
            shots[name][phase] = Picture(path, save(path, frame))
        dark["on"] = finish_spatial(dark["off"], dark["on"], STRENGTH)
        sources["on"] = finish_spatial(sources["off"], sources["on"], STRENGTH)
        strips[f"{name}-look-identity"] = {"negs-off": sources["off"], "negs-on": sources["on"],
                                         "darktable-off": dark["off"], "darktable-on": dark["on"]}
        compatibility[name] = style_distance(dark, sources, areas_for(dark["off"], bounds[name])) if common else {}
        print(name, "cross geometry", joint_geometry, flush=True)

    cases = fit_cases(shots)
    receipts = imported_exports(output, cases)
    scores = {}
    for name, case in cases.items():
        original = pixels(case.target)
        expected = finish_spatial(original, pixels(shots[name]["on"]), STRENGTH)
        declared = bounds[name] if records[name]["same_coordinates"] else {}
        rows, boards = compare_frames(output, name, case, original, expected, areas_for(original, declared), receipts)
        scores.update(rows)
        strips.update(boards)
    native_summary = {name: {key: value for key, value in row.items() if key not in PHASES} |
                      {phase: {"size": row[phase]["size"], "normalized_sha256": shots[name][phase].sha256,
                               "operations": row[phase]["operations"]} for phase in PHASES}
                      for name, row in records.items()}
    report = {"preset_pack_sha256": INTAKE["preset.zip"], "local_style_sha256": STYLE_SHA,
              "darktable_sha256": CLI_SHAS["5.6.2"], "negs_manifest_sha256": INTAKE["sources.json"],
              "originals_sha256": {key: INTAKE[file] for key, file in FILE_FOR.items()},
              "stable_algorithm": STABLE_SHA, "research_checkpoint": CHECKPOINT, "strength": STRENGTH,
              "native": native_summary, "same_name": compatibility, "ordinary_two_image": scores,
              "board_sha256": panel(output / "compare.png", dict(sorted(strips.items())))}
    (output / "results.json").write_text(json.dumps(report, indent=2, sort_keys=True) + "\n",
                                         encoding="utf-8", newline="\n")
    print("same name", {name: {zone: row["passed"] for zone, row in scores.items()}
                        for name, scores in compatibility.items()}, flush=True)


if __name__ == "__main__":
    parser = ArgumentParser(description=__doc__)
    parser.add_argument("base", type=Path)
    parser.add_argument("output", type=Path)
    parser.add_argument("--reverse", action="store_true")
    args = parser.parse_args()
    run(args.base, args.output, args.reverse)
