"""Run an actual authored tonal reference comparison across two target captures."""
from argparse import ArgumentParser
from hashlib import sha1, sha256
import json
from pathlib import Path
from time import monotonic
from xml.etree import ElementTree

import cv2
import numpy as np
from PIL import Image
import torch

from audit_playraw_sky_xmp import DERIVED, DT, RDF
from audit_variable_lighting_author_warmth import compare, standard_xmp
from probe_global_warm_light_look_overlap import cohorts
from probe_gros_local_editor_channel import serving
from probe_portrait_published_edits import LUMA, ROLES, diagnose_alignment, source_areas, stats
from probe_target_mirror_chroma import digest, json_to, panel, save
from probe_warmth_development_workbench import (
    Case, Picture, export_cases, read_export, record_routes, research13, stable,
)
from triplet_color import to_srgb


SOURCE_RAW = "DSCF6669.RAF"
LINUS = "a286f13c8459c7898aad01980c4d4361e6adef0ba2f6d9752d6c0ba988763b34"
ASSETS = {
    "first.jpg": (381893, "61f082aca7333aa489cad69aed5a162a47ea8e4e0b82414b09a0ac7b9b955230"),
    "second.jpg": (365332, "4ab0b0c2f7f87992991b9ce5cde96ee784ce58e4966904b7c8f43a8f9af8b961"),
    "first.xmp": (14879, "3c509772a09aa7a748164e3010094a9ddf0753500ce00e7985681f649b155920"),
}
LUMA_LIMITS = (16, 240)
BUDGET = 360
codes = np.arange(256, dtype=np.float64) / 255
LINEAR = np.where(codes <= .04045, codes / 12.92, ((codes + .055) / 1.055) ** 2.4)


def encoded_history(packet):
    root = ElementTree.fromstring(packet.rstrip(b"\0"))
    if any("HasExtendedXMP" in field for node in root.iter() for field in (node.tag, *node.attrib)):
        raise ValueError("History requires an unverified extended XMP")
    desc, = (node for node in root.iter(RDF+"Description") if DT+"history_end" in node.attrib)
    end = int(desc.attrib[DT+"history_end"])
    masks = [dict(record.attrib) for record in desc.findall(f"./{DT}masks_history/{RDF}Seq/{RDF}li")]
    rows = {}
    for record in desc.findall(f"./{DT}history/{RDF}Seq/{RDF}li"):
        values = {name.removeprefix(DT): value for name, value in record.attrib.items()}
        step = int(values["num"])
        if step >= end:
            continue
        key = f'{values["operation"]}/{values["multi_priority"]}'
        if key in rows and rows[key]["step"] >= step:
            raise ValueError("Effective sidecar history order changed")
        fields = ("params", "blendop_params")
        encoded = {field: sha256(values[field].encode("ascii")).hexdigest() for field in fields}
        rows[key] = dict(encoded, step=step, enabled=values["enabled"] == "1",
                         blend_version=values["blendop_version"], operation_version=values["modversion"])
    return dict(end=end, source=desc.get(DERIVED), mask_records=len(masks),
                order=[desc.get(DT + key) for key in ("iop_order_version", "iop_order_list")]), rows, masks


def measure_chroma(first, second, masks):
    measurements = {}
    for zone, valid in masks.items():
        a, b = first[valid], second[valid]
        support = np.logical_and.reduce([(img @ LUMA >= LUMA_LIMITS[0]) & (img @ LUMA <= LUMA_LIMITS[1])
                                         for img in (a, b)])
        if not support.any():
            measurements[zone] = dict(eligible=0, coverage=0., l1_median=None, signed_red_blue=None)
            continue
        fractions = [LINEAR[img[support]] for img in (a, b)]
        n, m = [value / value.sum(axis=1, keepdims=True) for value in fractions]
        shift = m - n
        measurements[zone] = dict(eligible=int(support.sum()), coverage=float(support.mean()),
                                  l1_median=float(np.median(np.abs(shift).sum(1))),
                                  signed_red_blue=float(np.median(shift[:, 0] - shift[:, 2])))
    return measurements


def source_pair(source, manifest):
    rows = json.loads(manifest.read_bytes())
    entries = {row["file"]: row for row in rows}
    if len(rows) != len(ASSETS) or entries.keys() != ASSETS.keys():
        raise ValueError("Unexpected source files")
    for filename, (size, expected) in ASSETS.items():
        row = entries[filename]
        path = source / filename
        if row["bytes"] != size or row["sha256"] != expected or path.stat().st_size != size or digest(path) != expected:
            raise ValueError(f"Registered source changed: {filename}")
    sidecar = encoded_history((source/"first.xmp").read_bytes())
    if sidecar[0]["source"] != SOURCE_RAW:
        raise ValueError("Published sidecar identifies another capture")
    photos, histories, profiles = {}, {}, {}
    for role in ROLES:
        path = source / f"{role}.jpg"
        data = path.read_bytes()
        if sha1(data).hexdigest() != Path(entries[path.name]["url"]).stem:
            raise ValueError("Original JPEG bytes failed the CDN identifier")
        packet, _, _ = standard_xmp(data)
        histories[role] = encoded_history(packet)
        with Image.open(path) as img:
            if img.format != "JPEG" or img.size != (720, 1080) or not img.info.get("icc_profile"):
                raise ValueError("Expected the original ICC tagged portrait export")
            converted, profiles[role] = to_srgb(img)
            photos[role] = np.asarray(converted)
    first, second = (histories[key] for key in ROLES)
    binding = compare(sidecar, first)
    if (binding != dict(changed_instances={}, mask_history_equal=True)
            or first[0]["order"] != sidecar[0]["order"]):
        raise ValueError("First author's JPEG and sidecar do not match")
    difference = compare(first, second)
    active = difference["changed_instances"]
    verified_tonal = (active and all(key.split("/")[0] in {"exposure", "filmicrgb"} for key in active)
                      and all(change == ["params"] for change in active.values())
                      and all(first[1][key]["enabled"] and second[1][key]["enabled"] for key in active)
                      and difference["mask_history_equal"] and first[0]["order"] == second[0]["order"])
    geometry = diagnose_alignment(*photos.values())
    aligned = geometry["gradient_cosine"] >= .95 and max(map(abs, geometry["shift"])) <= 1.5
    measurements = {}
    if aligned:
        masks = {"whole": np.ones(photos["first"].shape[:2], dtype=bool)}
        measurements = dict(delta=stats(*photos.values(), masks),
                            chroma=measure_chroma(*photos.values(), masks))
    return photos, dict(geometry=geometry, aligned=aligned, metadata=entries, sidecar=sidecar[0],
                        embedded={key: item[0] for key, item in histories.items()}, first_binding=binding,
                        difference=difference, verified_tonal=bool(verified_tonal), photos=profiles, measurements=measurements)


def run(base, source, manifest, out):
    start = monotonic()
    cv2.setNumThreads(1)
    torch.set_num_threads(4)
    photos, intake = source_pair(source, manifest)
    out.mkdir()
    if not intake["aligned"]:
        json_to(out / "results.json", dict(intake=intake, comparisons={}))
        return
    _, _, gros, gros_masks, _ = cohorts(base)["gros"]
    linus_path = base / "portrait-published-edits-a/linus/first.png"
    linus = read_export(linus_path, LINUS, (2200, 1866, 3))
    work = out / "inputs"
    work.mkdir()
    targets = {"gros": (gros, gros_masks), "linus": (linus, source_areas(linus))}
    references = {role: Picture(work / f"{role}.png", save(work / f"{role}.png", value))
                  for role, value in photos.items()}
    cases = {name: Case(Picture(work / f"{name}.png", save(work / f"{name}.png", pixels)), references, {})
             for name, (pixels, _) in targets.items()}
    receipts = {}
    for version, launch in (("stable", stable), ("13", research13)):
        folder = out / version
        folder.mkdir()
        with serving(launch(folder / "session")) as server:
            receipts[version] = export_cases(server, folder, cases)
            if version == "13":
                record_routes(folder / "session", receipts[version])
    results = {}
    for name, (target, masks) in targets.items():
        data, images = {}, {}
        for version, receipt in receipts.items():
            target_hash = cases[name].target.sha256
            identity = out / version / f"identity-{target_hash}.png"
            same = read_export(identity, receipt["identities"][target_hash], target.shape)
            np.testing.assert_array_equal(same, target)
            exports = receipt["outputs"][name]
            frames = {role: read_export(out / version / "cases" / name / f"{role}.png",
                                        exports[role]["output"], target.shape) for role in ROLES}
            data[version] = dict(delta=stats(*frames.values(), masks), chroma=measure_chroma(*frames.values(), masks))
            images[version] = frames
        results[name] = dict(versions=data, board=panel(out / f"{name}.png",
                             {"reference": photos, "original": {"target": target}, **images}))
    if monotonic() - start > BUDGET:
        raise TimeoutError("Tone-edit comparison exceeded the per-run machine budget")
    path = Path(__file__)
    json_to(out / "results.json", dict(intake=intake, comparisons=results, exports=receipts,
                                       script=digest(path), protocol=digest(path.with_name("portrait-author-tonal-edits-protocol.md"))))


if __name__ == "__main__":
    parser = ArgumentParser(description=__doc__)
    for field in ("base", "source", "manifest", "out"):
        parser.add_argument(field, type=Path)
    args = parser.parse_args()
    began = monotonic()
    run(args.base.absolute(), args.source.absolute(), args.manifest.absolute(), args.out.absolute())
    print(f"Elapsed: {monotonic() - began:.2f} seconds")
