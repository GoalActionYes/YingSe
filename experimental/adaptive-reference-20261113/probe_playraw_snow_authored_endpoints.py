"""Compare workbench exports from the two verified, separately published author endpoints."""
from argparse import ArgumentParser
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


def run(base, source, out):
    start = monotonic()
    torch.set_num_threads(4)
    _, published, checks = audit_sources(source)
    source_rec = {name: Picture(source/f"{name}.jpg", digest(source/f"{name}.jpg")) for name in ROLES}
    photos = cohorts(base)
    out.mkdir()
    cases = {}
    for family in FAMILIES:
        target = out/f"{family}-target.png"
        cases[family] = Case(Picture(target, save(target, photos[family][2])), source_rec, {})
    receipts = {}
    for version, factory in (("stable", stable), ("13", research13)):
        root = out/version
        root.mkdir()
        with serving(factory(root/"session")) as server:
            receipts[version] = export_cases(server, root, cases)
            record_routes(root/"session", receipts[version])
    json_to(out/"exports.json", receipts)
    results = {}
    for family, case in cases.items():
        _, _, original, areas, identities = photos[family]
        formats = {"target": {"original": original}, "published reference": published}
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
        results[family] = dict(target_sha256=identities["target"],
                               regions=engines, identity=True, board=panel(out/f"{family}-comparison.png", formats))
    if monotonic()-start > 240:
        raise TimeoutError("Exceeded four-minute workbench budget")
    script = Path(__file__)
    json_to(out/"results.json",dict(
        strength=STRENGTH, source=checks, published_difference=summarize(published["technical"],published["warm"]),
        published_geometry=gradient_match(published["technical"],published["warm"]),
        cases=results, exports_sha256=digest(out/"exports.json"),
        script_sha256=digest(script), protocol_sha256=digest(script.with_name("playraw-snow-authored-endpoints-protocol.md")),
    ))
    print(f"Elapsed: {monotonic()-start:.2f} seconds")


if __name__ == "__main__":
    parser = ArgumentParser(description=__doc__)
    for name in ("base","source","out"):
        parser.add_argument(name,type=Path)
    options = parser.parse_args()
    run(options.base.absolute(),options.source.absolute(),options.out.absolute())
