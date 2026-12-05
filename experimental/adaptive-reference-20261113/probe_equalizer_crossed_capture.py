"""Cross one documented selective edit with wide differences in real capture light."""

from argparse import ArgumentParser
from pathlib import Path
from time import monotonic
from zipfile import ZipFile
import json
import re

import numpy as np
import torch

from probe_commons_authored_portrait_replay import admit, pixels
from probe_darktable_author_color_equalizer import SOURCES, module, preset
from probe_darktable_embedded_history_replay import CLI_SHAS, render as develop
from probe_darktable_info_balance import output_metrics
from probe_equalizer_hue_replay import checker, design, geometry, lab, render
from probe_gros_local_editor_channel import serving
from probe_mit_raw_crossed_opposed import camera_fields
from probe_rawmakase_warm_portraits import areas_for
from probe_target_mirror_chroma import checked_json, digest, panel, save
from probe_warmth_development_workbench import CHECKPOINT, STRENGTH, Case, Picture, export_cases, read_export, research13
from render_rawtherapee_sky_pair import check
from spatial_render import finish_spatial


HERE = Path(__file__).resolve().parent
PROTOCOL = HERE / "equalizer-crossed-capture-protocol.md"
PRESETS = {
    "snow": ("DSC01834-2", PROTOCOL),
    "grass": ("DSC09067", HERE / "equalizer-crossed-positive-coverage-protocol.md"),
}
INPUTS = "fd0f302e257e80e3bb1389261a7dadff881133c24c384ffe44448df4e0ff07d2"
PREVIOUS = "8d6c991507df4220cf7aac5dd57d0999aec50fac39aaecc085ad8e585b2aea88"
COHORT = ("copyroom-0", "copyroom-4", "living-0", "living-4")
ROOMS = ("copyroom", "living")
STATES = ("off", "on")


def save_json(path, value):
    path.write_text(json.dumps(value, indent=2, sort_keys=True, allow_nan=False) + "\n", encoding="utf-8")


def native(base, cli, out, reverse, author_name="snow"):
    start = monotonic()
    if not all(path.is_absolute() and str(path).isascii() for path in (base, cli, out)):
        raise ValueError("Native decoding requires absolute ASCII paths")
    check(cli, CLI_SHAS["5.6.2"])
    rawdir = base / "mit-raw-crossed-opposed-source-a"
    records = checked_json(rawdir / "sources.json", INPUTS)
    files = {row["key"]: rawdir / row["file"] for row in records}
    if set(files) != set(COHORT):
        raise ValueError("Unexpected four RAW files")
    for row in records:
        check(files[row["key"]], row["sha256"])
    for room in ROOMS:
        if camera_fields(files[f"{room}-0"]) != camera_fields(files[f"{room}-4"]):
            raise ValueError(f"Capture settings differ for {room}")
    ref_name, protocol = PRESETS[author_name]
    donor = base / "darktable-info-equalizer-source-20261205" / f"{ref_name}.zip"
    check(donor, SOURCES[ref_name][0])
    with ZipFile(donor) as archive:
        _, params, blend, author = module(archive.read(f"{ref_name}.ARW.xmp"))
    out.mkdir()
    receipts = {}
    align = {}
    jobs = [(key, phase) for key in COHORT for phase in STATES]
    for key, phase in reversed(jobs) if reverse else jobs:
        role = f"{key}-{phase}"
        home = out / role
        image, receipt = develop(cli, files[key], preset(params, blend, phase == "on"), home)
        log = (home / "cli.log").read_text(encoding="utf-8", errors="replace")
        active = bool(re.search(r"process\s+CPU \[export\]\s+colorequal\b", log))
        if image is None or active != (phase == "on"):
            raise RuntimeError(f"Incomplete or incorrect module state for {role}: {receipt}")
        receipts[role] = {"sha256": save(out / f"{role}.png", image), "native_module_active": active, **receipt}
        print(role, image.shape, flush=True)
        if monotonic() - start > 600:
            raise TimeoutError("Native development budget exceeded")
    previous = base / "mit-raw-crossed-opposed-prepared-a"
    previous_records = checked_json(previous / "sources.json", PREVIOUS)["images"]
    def developed(role):
        return pixels(Picture(out / f"{role}.png", receipts[role]["sha256"]))
    for key in COHORT:
        original = developed(f"{key}-off")
        edited = developed(f"{key}-on")
        geometry_metrics, okay = admit(original, edited)
        if not okay:
            raise ValueError(f"Unregistered edit output: {key}")
        old = previous_records[key]["images"]["off"]["sha256"]
        earlier = pixels(Picture(previous / f"{key}-off.png", old))
        old_alignment = admit(original, earlier) if original.shape == earlier.shape else ({}, False)
        align[key] = {"on_off": geometry_metrics, "existing_regions_admitted": old_alignment[1],
                      "existing_regions_alignment": old_alignment[0]}
    save_json(out / "native-results.json", {"sources": INPUTS, "protocol": digest(protocol), "author": author,
                                           "author_zip": SOURCES[ref_name][0], "align": align, "outputs": receipts})
    print(f"Native development {monotonic() - start:.2f}s", flush=True)


def system(before, edited):
    mask = checker(before)
    colors = lab(before)[mask]
    difference = lab(edited)[mask] - colors
    u, v, _ = geometry(colors)
    goal = np.stack((difference[:, 0], u * difference[:, 1] + v * difference[:, 2],
                     u * difference[:, 2] - v * difference[:, 1]), axis=1)
    matrix = design(colors, 8).astype(np.float64)
    return matrix.T @ matrix, matrix.T @ goal


def calibrate(names, equations, originals, edits):
    lhs = sum(equations[name][0] for name in names)
    rhs = sum(equations[name][1] for name in names)
    coefficients = np.linalg.solve(lhs + 16. * np.eye(8), rhs)
    errors = {}
    for name in names:
        raw, graded = originals[name], edits[name]
        mask = ~checker(raw)
        errors[name] = float(np.abs(render(raw, coefficients)[mask].astype(np.int16) - graded[mask]).mean())
    return coefficients, {"reference_errors": errors, "accepted": all(value <= 3 for value in errors.values())}


def regions(original, expected, rectangles):
    measures = areas_for(original, rectangles)
    change = np.abs(expected.astype(np.int16) - original).mean(axis=2)
    return {**measures, "edited": change >= 3, "preserved": change <= 1}


def compare(source, out, reverse):
    torch.set_num_threads(4)
    native_manifest = json.loads((source / "native-results.json").read_bytes())
    matching = [protocol for archive, protocol in PRESETS.values()
                if native_manifest["author_zip"] == SOURCES[archive][0]]
    if len(matching) != 1 or native_manifest["sources"] != INPUTS or native_manifest["protocol"] != digest(matching[0]):
        raise ValueError("Wrong RAW cohort or settings")
    native_paths = native_manifest["outputs"]
    order = tuple(reversed(COHORT)) if reverse else COHORT
    before = {name: Picture(source / f"{name}-off.png", native_paths[f"{name}-off"]["sha256"]) for name in COHORT}
    after = {name: Picture(source / f"{name}-on.png", native_paths[f"{name}-on"]["sha256"]) for name in COHORT}
    cases = {name: Case(before[name], {f"{ref}-{phase}": by_name[ref]
                                        for ref in order if ref.split("-")[0] != name.split("-")[0]
                                        for phase, by_name in (("off", before), ("on", after))}, {})
             for name in order}
    out.mkdir()
    with serving(research13(out / "13" / "session")) as server:
        exports = export_cases(server, out / "13", cases)
    save_json(out / "exports.json", exports)
    originals = {name: pixels(before[name]) for name in COHORT}
    edited = {name: pixels(after[name]) for name in COHORT}
    equations = {name: system(originals[name], edited[name]) for name in COHORT}
    pooled = {room: calibrate([name for name in COHORT if name.split("-")[0] == room], equations,
                              originals, edited) for room in ROOMS}
    single = {name: calibrate([name], equations, originals, edited) for name in COHORT}

    predictions, hashes = {}, {}
    for key, case in cases.items():
        original = originals[key]
        identity = read_export(out / "13" / f"identity-{case.target.sha256}.png",
                               exports["identities"][case.target.sha256], original.shape)
        np.testing.assert_array_equal(identity, original)
        for ref_key in case.references:
            if not ref_key.endswith("-on"):
                continue
            ref = ref_key[:-3]
            tag = f"{key}-from-{ref}"
            archive = {state: read_export(out / "13" / "cases" / key / f"{ref}-{state}.png",
                                           exports["outputs"][key][f"{ref}-{state}"]["output"], original.shape)
                       for state in STATES}
            predictions[tag] = {"13": archive, "13-half": {state: finish_spatial(original, frame, .5)
                                                             for state, frame in archive.items()}}
            hashes[tag] = {}
            for arm, (coefficients, fit) in (("single-lamp", single[ref]), ("both-lamps", pooled[ref.split("-")[0]])):
                values = {"off": original, "on": finish_spatial(original, render(original, coefficients), STRENGTH)} if fit["accepted"] else archive
                predictions[tag][arm] = values
                hashes[tag][arm] = {state: save(out / f"{tag}-{arm}-{state}.png", frame) for state, frame in values.items()}
    bounds = json.loads((HERE / "mit-raw-crossed-opposed-regions.json").read_bytes())
    scores, native_edits, boards = {}, {}, {}
    for key in order:
        original = originals[key]
        expected = finish_spatial(original, edited[key], STRENGTH)
        rectangles = bounds[key.split("-")[0]] if native_manifest["align"][key]["existing_regions_admitted"] else {}
        areas = regions(original, expected, rectangles)
        change = expected.astype(np.int16) - original
        native_edits[key] = {"edited_pixels": int(areas["edited"].sum()), "preserved_pixels": int(areas["preserved"].sum()),
                             "whole_rgb8_mae": float(np.abs(change).mean()),
                             "expected_sha256": save(out / f"{key}-expected.png", expected)}
        for tag, frames in predictions.items():
            if not tag.startswith(key + "-from-"):
                continue
            scores[tag] = {arm: output_metrics(original, expected, pair, areas) for arm, pair in frames.items()}
            boards[tag] = {arm: pair["on"] for arm, pair in frames.items()}
            boards[tag]["native"] = expected
        print(key, native_edits[key]["edited_pixels"], flush=True)

    report = {"native_manifest_sha256": digest(source / "native-results.json"), "protocol": native_manifest["protocol"],
              "weights": CHECKPOINT, "score": scores, "paired_outputs": hashes,
              "native_edits": native_edits, "single": {key: fit for key, (_, fit) in single.items()},
              "both_lamps": {key: fit for key, (_, fit) in pooled.items()},
              "board": panel(out / "compare.png", dict(sorted(boards.items())))}
    save_json(out / "results.json", report)


if __name__ == "__main__":
    parser = ArgumentParser(description=__doc__)
    command = parser.add_subparsers(dest="command", required=True)
    run_native = command.add_parser("native")
    run_native.add_argument("base", type=Path)
    run_native.add_argument("cli", type=Path)
    run_native.add_argument("out", type=Path)
    run_native.add_argument("--author", dest="author_name", choices=tuple(PRESETS), default="snow")
    run_compare = command.add_parser("compare")
    run_compare.add_argument("source", type=Path)
    run_compare.add_argument("out", type=Path)
    for item in (run_native, run_compare):
        item.add_argument("--reverse", action="store_true")
    args = vars(parser.parse_args())
    task = args.pop("command")
    (native if task == "native" else compare)(**args)
