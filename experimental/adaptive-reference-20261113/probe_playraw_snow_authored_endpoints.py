"""Compare workbench exports from the two verified, separately published author endpoints."""
from argparse import ArgumentParser
import json
from pathlib import Path
from time import monotonic

import numpy as np
import torch

from probe_global_warm_light_look_overlap import cohorts
from probe_gros_local_editor_channel import serving
from probe_playraw_snow_authored_warmth import audit_sources, gradient_match, summarize
from probe_target_mirror_chroma import STRENGTH, digest, json_to, panel, save
from probe_warmth_development_workbench import (
    Case, Picture, export_cases, read_export, record_routes, research13, stable,
)
from spatial_render import finish_spatial


FAMILIES = ("mit", "gros")
ROLES = ("technical", "warm")
LUMA = np.array([.2126, .7152, .0722])


def measures(original, before, after, area):
    start, base, warm = (image[area].astype(np.int16) for image in (original, before, after))
    change = warm-base
    pixel_error = np.abs(change).mean(axis=-1)
    return dict(
        technical_error=float(np.abs(base-start).mean()),
        warm_error=float(np.abs(warm-start).mean()),
        change_mae=float(pixel_error.mean()),
        change_area_over_3=float((pixel_error>3).mean()),
        median_rgb=np.median(change, axis=0).tolist(),
        red_minus_blue=float(np.median(change[:,0]-change[:,2])),
        luma=float(np.median(change@LUMA)),
    )


def run(base, source, out, *, isolated=None):
    start = monotonic()
    torch.set_num_threads(4)
    _, published, checks = audit_sources(source)
    source_rec = {name: Picture(source/f"{name}.jpg", digest(source/f"{name}.jpg")) for name in ROLES}
    protocol = Path(__file__).with_name("playraw-snow-authored-endpoints-protocol.md")
    reference_label = "published reference"
    if isolated is not None:
        result_path = isolated/"results.json"
        replay = json.loads(result_path.read_bytes())
        if not (replay["opencl"] and replay["geometry_passed"] and replay["one_author_switch_measurable"]):
            raise ValueError("Author switch did not pass the native source checks")
        source_rec, published = {}, {}
        for role, state in zip(ROLES, ("off","on"), strict=True):
            path = isolated/state/"render.png"
            identity = replay["exports"][state]["sha256"]
            source_rec[role] = Picture(path,identity)
            published[role] = read_export(path,identity,(1080,1440,3))
        checks = dict(checks, isolated_replay_sha256=digest(result_path), native_pixels=replay["readouts"]["replay_added"])
        protocol = Path(__file__).parents[2]/"docs/research/2026-12-04-snow-opencl-protocol.md"
        reference_label = "isolated switch: off / on"
    photos = cohorts(base)
    out.mkdir()
    cases = {}
    for family in FAMILIES:
        target = out/f"{family}-target.png"
        cases[family] = Case(Picture(target, save(target, photos[family][2])), source_rec, {})
    receipts = {}
    engines_to_run = (("stable", stable), ("13", research13)) if isolated is None else (("13", research13),)
    for version, factory in engines_to_run:
        root = out/version
        root.mkdir()
        with serving(factory(root/"session")) as server:
            receipts[version] = export_cases(server, root, cases)
            record_routes(root/"session", receipts[version])
    json_to(out/"exports.json", receipts)
    results = {}
    for family, case in cases.items():
        _, _, original, areas, identities = photos[family]
        formats = {"target": {"original": original}, reference_label: published}
        engines = {}
        for version, receipt in receipts.items():
            outputs = {role: read_export(out/version/"cases"/family/f"{role}.png",
                                         receipt["outputs"][family][role]["output"], original.shape)
                       for role in ROLES}
            same = read_export(out/version/f"identity-{case.target.sha256}.png",
                               receipt["identities"][case.target.sha256], original.shape)
            if not np.array_equal(same, original):
                raise ValueError("Existing same-image path changed")
            formats[version] = outputs
            engines[version] = {name: measures(original, *outputs.values(), area) for name,area in areas.items()}
            if isolated is not None:
                half = {role: finish_spatial(original, image, .5) for role, image in outputs.items()}
                for role, frame in half.items():
                    save(out/f"{family}-half-{role}.png", frame)
                formats["13 half"] = half
                engines["13 half"] = {name: measures(original, *half.values(), area) for name,area in areas.items()}
        results[family] = dict(target_sha256=identities["target"],
                               regions=engines, identity=True, board=panel(out/f"{family}-comparison.png", formats))
    if monotonic()-start > 240:
        raise TimeoutError("Exceeded four-minute workbench budget")
    script = Path(__file__)
    json_to(out/"results.json",dict(
        strength=STRENGTH, source=checks, published_difference=summarize(published["technical"],published["warm"]),
        published_geometry=gradient_match(published["technical"],published["warm"]),
        cases=results, exports_sha256=digest(out/"exports.json"),
        script_sha256=digest(script), protocol_sha256=digest(protocol),
    ))
    print(f"Elapsed: {monotonic()-start:.2f} seconds")


if __name__ == "__main__":
    parser = ArgumentParser(description=__doc__)
    for name in ("base","source","out"):
        parser.add_argument(name,type=Path)
    parser.add_argument("--isolated", type=Path)
    options = parser.parse_args()
    run(options.base.absolute(),options.source.absolute(),options.out.absolute(), isolated=options.isolated)
