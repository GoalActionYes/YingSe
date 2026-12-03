"""Test opposed published looks with ordinary two-image exports."""

from argparse import ArgumentParser
from hashlib import sha1
import json
import os
from pathlib import Path
import subprocess
from time import monotonic

import numpy as np
from PIL import Image
import torch

from probe_commons_authored_portrait_replay import admit, pixels
from probe_lutbench_shared_look_coverage import measure
from probe_rawmakase_warm_portraits import areas_for, imported_exports
from probe_target_mirror_chroma import digest, json_to, panel, save
from probe_warmth_development_workbench import CHECKPOINT, STABLE_SHA, STRENGTH, Case, Picture, read_export
from spatial_render import finish_spatial


PHASES = ("off", "warm", "cool")
PRESETS = {"warm": "10ff005f83ed4b4fe6269053b83e78d934abcfd6",
           "cool": "f1ff84a4ced536588739d0125dc189b24be1c6c6"}
PROTOCOL = Path(__file__).with_name("signature-portrait-opposed-grades-protocol.md")


def prepare(source, executable, output, reverse, *, cohort=("arcade", "wall", "brick")):
    started = monotonic()
    entries = json.loads((source / "sources.json").read_bytes())
    if tuple(row["key"] for row in entries) != cohort:
        raise ValueError("Unexpected source cohort")
    presets = {phase: source / f"{phase.title()}.xmp" for phase in PRESETS}
    for phase, path in presets.items():
        blob = path.read_bytes()
        fingerprint = sha1(f"blob {len(blob)}\0".encode() + blob).hexdigest()
        if fingerprint != PRESETS[phase]:
            raise ValueError(f"Unexpected release preset: {path.name}")
    output.mkdir()
    env = {**os.environ, "RAWMAKASE_DATA_DIR": str((output / "app-data").resolve())}
    records = {}
    for row in entries[::-1] if reverse else entries:
        name = row["key"]
        raw = source / row["file"]
        if raw.stat().st_size != row["bytes"] or digest(raw) != row["sha256"]:
            raise ValueError(f"Publisher RAW mismatch: {row['file']}")
        rendered = {}
        for phase in PHASES:
            path = output / f"{name}-{phase}.png"
            command = [str(executable), "render", str(raw), str(path), "--max-edge", "1024", "--color-space", "srgb"]
            if phase in presets:
                command.extend(("--xmp", str(presets[phase])))
            done = subprocess.run(command, env=env, capture_output=True, text=True, encoding="utf-8",
                                  errors="replace", timeout=60, check=False,
                                  creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0))
            (output / f"{name}-{phase}.log").write_text(done.stdout + done.stderr, encoding="utf-8")
            done.check_returncode()
            with Image.open(path) as image:
                if image.mode != "RGB" or image.format != "PNG" or max(image.size) != 1024:
                    raise ValueError(f"Unexpected render: {path.name}")
                profile = image.info.get("icc_profile")
                if not profile:
                    raise ValueError(f"Missing sRGB profile: {path.name}")
                rendered[phase] = {"sha256": digest(path), "size": list(image.size), "icc": True}
        images = {p: pixels(Picture(output / f"{name}-{p}.png", rendered[p]["sha256"])) for p in PHASES}
        alignment = {}
        for phase in PRESETS:
            metrics, passed = admit(images["off"], images[phase])
            alignment[phase] = {"metrics": metrics, "admitted": passed and not np.array_equal(images["off"], images[phase])}
        records[name] = {"input": row, "images": rendered, "alignment": alignment}
        print(name, {key: val["admitted"] for key, val in alignment.items()}, flush=True)
    palette = {phase: {"git_blob": PRESETS[phase], "sha256": digest(path)} for phase, path in presets.items()}
    json_to(output / "sources.json", {"presets": palette, "renderer": digest(executable),
                                      "images": dict(sorted(records.items()))})
    print(f"Prepared after {monotonic() - started:.2f}s", flush=True)


def passed_image(regions):
    return all(row["available"] and row["mae"] <= 3 and (
        row["projection"] is None or .75 <= row["projection"] <= 1.25
    ) for row in regions.values())


def compare(name, case, pictures, bounds, receipts, output):
    original = pixels(case.target)
    expected = {p: finish_spatial(original, pixels(pictures[p]), STRENGTH) for p in PHASES}
    zones = areas_for(original, bounds)
    target_hash = case.target.sha256
    for ver, receipt in receipts.items():
        identity = read_export(output / ver / f"identity-{target_hash}.png", receipt["identities"][target_hash], original.shape)
        np.testing.assert_array_equal(identity, original)
    scores, boards, renders = {}, {}, {}
    for label, ref in case.references.items():
        phase = label.rsplit("-", 1)[1]
        frames = {ver: read_export(output / ver / "cases" / name / f"{label}.png",
                                   receipt["outputs"][name][label]["output"], original.shape)
                  for ver, receipt in receipts.items()}
        frames["half"] = finish_spatial(original, frames["13"], .5)
        absolute = {ver: {zone: measure(frame, original, expected[phase], mask) for zone, mask in zones.items()}
                    for ver, frame in frames.items()}
        renders[label] = frames
        scores[label] = {"regions": absolute, "passes": {ver: passed_image(value) for ver, value in absolute.items()},
                         "half_sha256": save(output / f"{name}-from-{label}-half.png", frames["half"])}
        boards[f"{name}-from-{label}"] = {"original": original, "reference": pixels(ref),
                                        "1.3": frames["stable"], "13": frames["13"], "expected": expected[phase]}
    expected_zones = {p: {z: measure(expected[p], original, expected[p], mask) for z, mask in zones.items()}
                      for p in PRESETS}
    opposites = {}
    for zone in zones:
        warm = expected_zones["warm"][zone]
        cool = expected_zones["cool"][zone]
        opposites[zone] = bool(warm.get("projection") and cool.get("projection") and
                               warm["red_minus_blue"] * cool["red_minus_blue"] < 0)
    responses = {}
    for ref in {label.rsplit("-", 1)[0] for label in renders}:
        baseline = renders[f"{ref}-off"]
        responses[ref] = {p: {ver: {zone: measure(frame, original, expected[p], mask, baseline[ver])
                                      for zone, mask in zones.items()}
                              for ver, frame in renders[f"{ref}-{p}"].items()} for p in PRESETS}
    details = {"same_image": True, "expected": expected_zones, "opposed_regions": opposites,
               "absolute": scores, "responses": responses}
    return details, boards


def run(prepared, regions, output, reverse):
    started = monotonic()
    torch.set_num_threads(4)
    prep = json.loads((prepared / "sources.json").read_bytes())
    bounds = json.loads(regions.read_bytes())
    admitted = {key: row for key, row in prep["images"].items()
                if all(value["admitted"] for value in row["alignment"].values())}
    order = sorted(admitted, reverse=reverse)
    if len(order) < 2 or set(bounds) != set(order):
        raise ValueError("Need at least two admitted originals with frozen region measurements")
    pictures = {name: {p: Picture(prepared / f"{name}-{p}.png", admitted[name]["images"][p]["sha256"])
                       for p in PHASES} for name in order}
    cases = {name: Case(pictures[name]["off"], {f"{other}-{p}": pictures[other][p] for other in order
                                              if other != name for p in PHASES}, {}) for name in order}
    output.mkdir()
    receipts = imported_exports(output, cases)
    json_to(output / "exports.json", receipts)
    results, boards = {}, {}
    for name, case in cases.items():
        details, images = compare(name, case, pictures[name], bounds[name], receipts, output)
        results[name] = details
        boards.update(images)
        print(name, details["opposed_regions"], flush=True)
    comparison = panel(output / "compare.png", dict(sorted(boards.items())))
    if monotonic() - started > 360:
        raise TimeoutError("Two-image run exceeded its machine budget")
    json_to(output / "results.json", {"sources": prep, "protocol": digest(PROTOCOL), "regions": bounds,
                                      "versions": {"1.3": STABLE_SHA, "13": CHECKPOINT}, "strength": STRENGTH,
                                      "results": dict(sorted(results.items())), "comparison": comparison})
    print(f"Completed after {monotonic() - started:.2f}s", flush=True)


if __name__ == "__main__":
    parser = ArgumentParser(description=__doc__)
    subcommands = parser.add_subparsers(dest="action", required=True)
    for name, arguments, handler in (
        ("prepare", ("source", "executable", "output"), prepare),
        ("run", ("prepared", "regions", "output"), run),
    ):
        command = subcommands.add_parser(name)
        for arg in arguments:
            command.add_argument(arg, type=Path)
        command.add_argument("--reverse", action="store_true")
        command.set_defaults(handler=handler)
    params = vars(parser.parse_args())
    handler = params.pop("handler")
    del params["action"]
    handler(**params)
