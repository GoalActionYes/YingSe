"""Compare cross-person grading under two real capture lights and two deliberate edits."""

from argparse import ArgumentParser
import json
from pathlib import Path
from shutil import copyfile
from time import monotonic

import numpy as np
import torch

from probe_commons_authored_portrait_replay import admit, pixels, replay
from probe_lutbench_shared_look_coverage import measure
from probe_rawmakase_warm_portraits import areas_for, imported_exports
from probe_signature_portrait_opposed_grades import PHASES, compare, passed_image, prepare
from probe_target_mirror_chroma import digest, json_to, panel, save
from probe_warmth_development_workbench import CHECKPOINT, STABLE_SHA, STRENGTH, Case, Picture, read_export
from spatial_render import finish_spatial


FAMILY = {"p2": "p3", "p3": "p4", "p4": "p2"}
LAMPS = ("warm", "cold")
COHORT = tuple(f"{person}-{lamp}" for person in FAMILY for lamp in LAMPS)
FILES = Path(__file__).parent
PROTOCOL = FILES / "gros-capture-opposed-grades-protocol.md"
REGIONS = FILES / "gros-capture-opposed-grades-regions.json"
SOURCES = FILES / "gros-capture-opposed-grades-sources.json"


def develop(base, renderer, output, reverse):
    entries = json.loads(SOURCES.read_bytes())
    source = output.with_name(output.name + "-source")
    source.mkdir()
    local_rows = []
    for row in entries:
        path = base / row["file"]
        if path.stat().st_size != row["bytes"] or digest(path) != row["sha256"]:
            raise ValueError(f"Original JPEG mismatch: {row['key']}")
        filename = f"{row['key']}.jpg"
        copyfile(path, source / filename)
        local_rows.append({**row, "archive_path": row["file"], "file": filename})
    for phase in PHASES[1:]:
        name = f"{phase.title()}.xmp"
        copyfile(base / "signature-portrait-opposed-grades-source-a" / name, source / name)
    json_to(source / "sources.json", local_rows)
    prepare(source, renderer, output, reverse, cohort=COHORT)


def pictures_and_cases(prepared, source, reverse):
    order = COHORT[::-1] if reverse else COHORT
    pictures = {}
    for key in order:
        row = source["images"][key]
        if not all(result["admitted"] for result in row["alignment"].values()):
            raise ValueError(f"Same-image development did not align: {key}")
        pictures[key] = {phase: Picture(prepared / f"{key}-{phase}.png", row["images"][phase]["sha256"])
                         for phase in PHASES}
    cases = {}
    for key in order:
        donor = FAMILY[key.rsplit("-", 1)[0]]
        refs = {f"{other}-{phase}": pictures[other][phase] for other in order
                if other.rsplit("-", 1)[0] == donor for phase in PHASES}
        cases[key] = Case(pictures[key]["off"], refs, {})
    return pictures, cases


def paired_diagnostic(key, case, pictures, bounds, output):
    original = pixels(case.target)
    masks = areas_for(original, bounds)
    expected = {phase: finish_spatial(original, pixels(pictures[key][phase]), STRENGTH) for phase in PHASES}
    diagnostic = {}
    for label, picture in case.references.items():
        donor, phase = label.rsplit("-", 1)
        fit = {"accepted": True, "identity": True}
        frame = original
        if phase != "off":
            frame, fit = replay(pixels(pictures[donor]["off"]), pixels(picture), original)
        diagnostic[label] = {"fit": fit}
        if frame is None:
            continue
        scores = {area: measure(frame, original, expected[phase], mask) for area, mask in masks.items()}
        diagnostic[label].update(regions=scores, passed=passed_image(scores),
                                 sha256=save(output / f"{key}-from-{label}-paired.png", frame))
    return diagnostic


def capture_checks(cases, pictures, bounds, receipts, output):
    checks = {}
    for person in FAMILY:
        warm, cold = (f"{person}-{lamp}" for lamp in LAMPS)
        keys = (warm, cold)
        originals = {key: pixels(pictures[key]["off"]) for key in keys}
        geometry, registered = admit(originals[cold], originals[warm])
        masks = {key: areas_for(originals[key], bounds[key]) for key in keys}
        base_means = {key: {area: originals[key][masks[key][area]].mean(axis=0) for area in bounds[key]}
                      for key in keys}
        deltas = {area: (base_means[warm][area] - base_means[cold][area]).tolist() for area in bounds[warm]}
        residuals = {}
        for label in sorted(cases[warm].references):
            phase = label.rsplit("-", 1)[1]
            by_lamp = {}
            for key in keys:
                original = originals[key]
                truth = finish_spatial(original, pixels(pictures[key][phase]), STRENGTH)
                frames = {ver: read_export(output / ver / "cases" / key / f"{label}.png",
                                           receipt["outputs"][key][label]["output"], original.shape)
                          for ver, receipt in receipts.items()}
                frames["half"] = finish_spatial(original, frames["13"], .5)
                by_lamp[key] = {
                    area: {ver: (frame[mask].astype(np.int16) - truth[mask]).mean(axis=0)
                           for ver, frame in frames.items()} for area in bounds[key]
                    for mask in (masks[key][area],)
                }
            residuals[label] = {area: {ver: float(np.abs(value - by_lamp[cold][area][ver]).mean())
                                       for ver, value in values.items()}
                                for area, values in by_lamp[warm].items()}
        checks[person] = {"geometry": geometry, "registered": registered,
                          "rgb_warm_minus_cold": deltas, "retention_error": residuals}
    return checks


def run(prepared, output, reverse):
    started = monotonic()
    torch.set_num_threads(4)
    bounds = json.loads(REGIONS.read_bytes())
    source = json.loads((prepared / "sources.json").read_bytes())
    pictures, cases = pictures_and_cases(prepared, source, reverse)
    if set(bounds) != set(cases) or {frozenset(areas) for areas in bounds.values()} != {
        frozenset(("cheek_left", "cheek_right", "screen"))
    }:
        raise ValueError("Missing frozen region definitions")
    output.mkdir()
    receipts = imported_exports(output, cases)
    json_to(output / "exports.json", receipts)
    details, boards = {}, {}
    for key, case in cases.items():
        details[key], strips = compare(key, case, pictures[key], bounds[key], receipts, output)
        details[key]["paired_diagnostic"] = paired_diagnostic(key, case, pictures, bounds[key], output)
        boards.update(strips)
        print(key, details[key]["opposed_regions"], flush=True)
    comparison = panel(output / "compare.png", dict(sorted(boards.items())))
    checks = capture_checks(cases, pictures, bounds, receipts, output)
    json_to(output / "results.json", {
        "protocol": digest(PROTOCOL), "source": source, "region_manifest": digest(REGIONS),
        "versions": {"stable": STABLE_SHA, "13": CHECKPOINT}, "strength": STRENGTH,
        "regions": bounds, "capture_checks": checks, "results": details, "comparison": comparison,
    })
    print(f"Compared in {monotonic() - started:.2f}s", flush=True)


if __name__ == "__main__":
    parser = ArgumentParser(description=__doc__)
    commands = parser.add_subparsers(dest="action", required=True)
    for name, paths, handler in (
        ("prepare", ("base", "renderer", "output"), develop),
        ("run", ("prepared", "output"), run),
    ):
        command = commands.add_parser(name)
        for arg in paths:
            command.add_argument(arg, type=Path)
        command.add_argument("--reverse", action="store_true")
        command.set_defaults(handler=handler)
    params = vars(parser.parse_args())
    handler = params.pop("handler")
    del params["action"]
    handler(**params)
