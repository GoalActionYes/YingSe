"""Cross actual capture lights with opposed RAW-development presets."""

from argparse import ArgumentParser
import json
from pathlib import Path
from time import monotonic

import numpy as np
from PIL import Image
import torch

from probe_commons_authored_portrait_replay import admit, pixels
from probe_rawmakase_warm_portraits import imported_exports
from probe_signature_portrait_opposed_grades import PHASES, compare, prepare
from probe_target_mirror_chroma import digest, json_to, panel
from probe_warmth_development_workbench import CHECKPOINT, STABLE_SHA, STRENGTH, Case, Picture, read_export
from spatial_render import finish_spatial


COHORT = ("copyroom-0", "copyroom-4", "living-0", "living-4")
ROOMS = ("copyroom", "living")
LAMPS = ("0", "4")
PROTOCOL = Path(__file__).with_name("mit-raw-crossed-opposed-protocol.md")


def camera_fields(path):
    exif = Image.Exif()
    exif.load(path.read_bytes())
    tags = exif.get_ifd(34665)
    return {"make": exif[271], "model": exif[272], "orientation": exif[274],
            "shutter": float(tags[33434]), "aperture": float(tags[33437]),
            "iso": tags[34855], "white_balance_mode": tags.get(41987),
            "focal_mm": float(tags[37386])}


def develop(source, renderer, output, reverse):
    manifest = json.loads((source / "sources.json").read_bytes())
    camera = {row["key"]: camera_fields(source / row["file"]) for row in manifest}
    for room in ROOMS:
        a, b = (camera[f"{room}-{lamp}"] for lamp in LAMPS)
        if a != b:
            raise ValueError(f"Camera metadata differ at fixed exposure index: {room}: {a} != {b}")
    prepare(source, renderer, output, reverse, cohort=COHORT)
    rendered = json.loads((output / "sources.json").read_bytes())
    lighting = {}
    for room in ROOMS:
        images = [pixels(Picture(output / f"{room}-{lamp}-off.png",
                                 rendered["images"][f"{room}-{lamp}"]["images"]["off"]["sha256"])) for lamp in LAMPS]
        metrics, registered = admit(*images)
        delta = images[1].astype(np.int16) - images[0]
        lighting[room] = {"registered": registered, "geometry": metrics,
                          "median_rgb_change": np.median(delta, axis=(0, 1)).tolist(),
                          "mean_abs_rgb_change": float(np.abs(delta).mean())}
    json_to(output / "capture.json", {"camera": dict(sorted(camera.items())), "lighting": lighting})
    print("Capture geometry", {room: rec["registered"] for room, rec in lighting.items()}, flush=True)


def cases_for(pictures, order):
    cases = {}
    for name in order:
        room = name.rsplit("-", 1)[0]
        refs = {f"{other}-{phase}": pictures[other][phase] for other in order
                if other.rsplit("-", 1)[0] != room for phase in PHASES}
        cases[name] = Case(pictures[name]["off"], refs, {})
    return cases


def run(prepared, bounds_path, output, reverse):
    started = monotonic()
    torch.set_num_threads(4)
    bounds = json.loads(bounds_path.read_bytes())
    source = json.loads((prepared / "sources.json").read_bytes())
    lighting = json.loads((prepared / "capture.json").read_bytes())
    order = COHORT[::-1] if reverse else COHORT
    pictures = {}
    for name in order:
        row = source["images"][name]
        if not all(value["admitted"] for value in row["alignment"].values()):
            raise ValueError(f"Development alignment failed: {name}")
        pictures[name] = {p: Picture(prepared / f"{name}-{p}.png", row["images"][p]["sha256"]) for p in PHASES}
    cases = cases_for(pictures, order)
    output.mkdir()
    receipts = imported_exports(output, cases)
    json_to(output / "exports.json", receipts)
    details, boards = {}, {}
    for name, case in cases.items():
        room = name.rsplit("-", 1)[0]
        outcome, strips = compare(name, case, pictures[name], bounds[room], receipts, output)
        details[name] = outcome
        boards.update(strips)
        print(name, outcome["opposed_regions"], flush=True)
    lighting_checks = light_checks(cases, pictures, bounds, receipts, output)
    board = panel(output / "compare.png", dict(sorted(boards.items())))
    json_to(output / "results.json", {"protocol": digest(PROTOCOL), "sources": source, "lighting": lighting,
                                      "versions": {"stable": STABLE_SHA, "13": CHECKPOINT}, "strength": STRENGTH,
                                      "regions": bounds, "results": dict(sorted(details.items())),
                                      "target_light_gap": lighting_checks, "comparison": board})
    print(f"Completed in {monotonic() - started:.2f}s", flush=True)


def light_checks(cases, pictures, bounds, receipts, output):
    checks = {}
    for room in ROOMS:
        lamp_a, lamp_b = (f"{room}-{lamp}" for lamp in LAMPS)
        errors = {}
        for ref in sorted(cases[lamp_a].references):
            phase = ref.rsplit("-", 1)[1]
            by_lamp = {}
            for target in (lamp_a, lamp_b):
                original, edited = (pixels(pictures[target][label]) for label in ("off", phase))
                expected = finish_spatial(original, edited, STRENGTH)
                outputs = {ver: read_export(output / ver / "cases" / target / f"{ref}.png",
                           rec["outputs"][target][ref]["output"], original.shape) for ver, rec in receipts.items()}
                outputs["half"] = finish_spatial(original, outputs["13"], .5)
                by_lamp[target] = {}
                for zone, boxes in bounds[room].items():
                    mask = np.zeros(original.shape[:2], dtype=bool)
                    for x0, y0, x1, y1 in boxes:
                        mask[y0:y1, x0:x1] = True
                    by_lamp[target][zone] = {ver: (frame[mask].astype(np.int16) - expected[mask]).mean(axis=0)
                                             for ver, frame in outputs.items()}
            errors[ref] = {zone: {ver: float(np.abs(by_lamp[lamp_b][zone][ver] - value).mean())
                                  for ver, value in checks_a.items()}
                           for zone, checks_a in by_lamp[lamp_a].items()}
        checks[room] = errors
    return checks


if __name__ == "__main__":
    parser = ArgumentParser(description=__doc__)
    commands = parser.add_subparsers(dest="action", required=True)
    for name, arguments, handler in (
        ("prepare", ("source", "renderer", "output"), develop),
        ("run", ("prepared", "bounds_path", "output"), run),
    ):
        command = commands.add_parser(name)
        for arg in arguments:
            command.add_argument(arg, type=Path)
        command.add_argument("--reverse", action="store_true")
        command.set_defaults(handler=handler)
    params = vars(parser.parse_args())
    handler = params.pop("handler")
    del params["action"]
    handler(**params)
