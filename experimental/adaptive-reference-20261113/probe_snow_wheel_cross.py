"""Render one author's native grading operator on a second RAW and score normal two-image exports."""

from argparse import ArgumentParser
import json
from pathlib import Path
import re
from time import monotonic
from xml.etree import ElementTree

import numpy as np
from PIL import Image
import torch

from probe_gros_local_editor_channel import serving
from probe_playraw_flash_room import RAW, XMP, darktable_off
from probe_playraw_snow_authored_warmth import (
    BOXES, CLI_SHA, DT, RDF, audit_sources, description, render, write_json,
)
from probe_target_mirror_chroma import digest, panel, save
from probe_warmth_development_workbench import (
    Case, Picture, STRENGTH, export_cases, read_export, record_routes, research13, stable,
)
from spatial_render import finish_spatial


TARGET_SIZE = (1024, 682)
TARGET_ZONES = Path(__file__).with_name("playraw-terry-opencl-regions.json")
PROTOCOL = Path(__file__).parents[2] / "docs/research/2026-12-04-snow-wheel-cross-protocol.md"
SNOW_PNG = {
    "off": "48506c35747c94b4b7781a1f3daa40f3e1eb1d1dd5800c9117e3838ea40372b4",
    "on": "5b1d329cc010e175d49c567363fd7d57475e1e023d45d2a433a77cb056c683b9",
}


def history(data):
    return description(data).find(f"{DT}history/{RDF}Seq")


def authored_profiles(donor, target):
    author, = (m[0] for m in re.finditer(rb"<rdf:li\s+[^>]*>", donor)
               if b'darktable:num="23"' in m[0] and b'darktable:operation="colorbalancergb"' in m[0])
    base = darktable_off(target)
    base_entries = list(history(base))
    if len(base_entries) != 17 or any(x.get(DT+"operation") == "colorbalancergb" for x in base_entries):
        raise ValueError("Unexpected target history or existing color balance instance")
    replacement = author.replace(b'darktable:num="23"', b'darktable:num="17"')
    replacement = replacement.replace(b'darktable:multi_priority="1"', b'darktable:multi_priority="0"')
    on = base.replace(b'darktable:history_end="17"', b'darktable:history_end="18"', 1)
    suffix = b'</rdf:Seq>\n   </darktable:history>'
    if on.count(suffix) != 1:
        raise ValueError("Target history boundary changed")
    on = on.replace(suffix, replacement + b"\n    " + suffix)
    off_marker = replacement.replace(b'darktable:enabled="1"', b'darktable:enabled="0"')
    if on.count(replacement) != 1:
        raise ValueError("Expected one copy of the authored color wheel")
    off = on.replace(replacement, off_marker)
    donor_entry = history(donor)[23]
    for profile, enabled in ((on, "1"), (off, "0")):
        entries = list(history(profile))
        if [e.attrib for e in entries[:-1]] != [e.attrib for e in base_entries]:
            raise ValueError("An existing target module changed")
        last = entries[-1].attrib
        expected = dict(donor_entry.attrib)
        expected.update({DT+"num":"17", DT+"enabled":enabled, DT+"multi_priority":"0"})
        if last != expected:
            raise ValueError("The copied author settings changed")
        if ElementTree.tostring(description(profile).find(DT+"masks_history")) != ElementTree.tostring(
                description(base).find(DT+"masks_history")):
            raise ValueError("Target mask history changed")
    if sum(x != y for x,y in zip(on, off, strict=True)) != 1:
        raise ValueError("Expected a single enable byte")
    return {"original":base,"off":off,"on":on}


def native(source, donor, cli, output, reverse):
    if any(not p.is_absolute() or not p.as_posix().isascii() for p in (source, cli, output)):
        raise ValueError("Use an ASCII alias for the native render")
    raw = source/"DSCF8379.raf"
    profile = source/"terry.xmp"
    if (digest(raw), digest(profile), digest(cli)) != (RAW, XMP, CLI_SHA):
        raise ValueError("Target or author renderer identity changed")
    files, _, _ = audit_sources(donor)
    profiles = authored_profiles(files["warm.xmp"], profile.read_bytes())
    output.mkdir()
    shared = output/"cache"
    deadline = monotonic() + 240
    receipts, images = {}, {}
    for key in reversed(profiles) if reverse else profiles:
        path = output/key
        rgb, receipt = render(raw, cli, path, profiles[key], deadline, opencl=True,
                              shared_cache=shared, output_size=TARGET_SIZE)
        lines = (path/"editor.log").read_text(encoding="utf-8",errors="replace").splitlines()
        modules = [m[1] for line in lines
                   if (m := re.search(r"\bprocess(?:\s+tiling)?\s+(?:CL\d+|CPU) \[export\]\s+(\S+)",line))]
        if "sigmoid" not in modules or ("colorbalancergb" in modules) != (key == "on"):
            raise ValueError(f"Unexpected native pipeline in {key}")
        if key == "on" and modules.index("colorbalancergb") >= modules.index("sigmoid"):
            raise ValueError("Color wheel must precede display tone mapping")
        images[key] = rgb
        receipts[key] = dict(receipt, settings_sha256=digest(path/"settings.xmp"), modules=modules)
        print(f"{key}: {receipt['pixels_sha256']}", flush=True)
    np.testing.assert_array_equal(images["original"],images["off"])
    before, after = images["off"],images["on"]
    interior = ((before >= 16) & (before <= 239)).all(axis=-1)
    endpoints = ((after == 0) | (after == 255)).any(axis=-1) & interior
    record = dict(arms=receipts, target_raw_sha256=RAW, original_xmp_sha256=XMP, cli_sha256=CLI_SHA,
                  original_off_exact=True, interior_count=int(interior.sum()),
                  new_endpoint_count=int(endpoints.sum()), protocol_sha256=digest(PROTOCOL))
    write_json(output/"results.json",record)


def checks(original, expected, off, on, boxes):
    result = {}
    areas = {"whole":np.s_[:,:], **{key:np.s_[y0:y1,x0:x1] for key,(x0,y0,x1,y1) in boxes.items()}}
    for key, area in areas.items():
        base, answer, closed, opened = (rgb[area].astype(np.float64) for rgb in (original, expected, off, on))
        actual = opened-closed
        desired = answer-base
        signal = float(np.abs(desired).mean())
        response = float((actual*desired).sum()/(desired*desired).sum()) if signal > 1 else None
        row = dict(
            desired_mae=signal, off_mae=float(np.abs(closed-base).mean()),
            on_mae=float(np.abs(opened-answer).mean()), response_mae=float(np.abs(actual-desired).mean()),
            response=response, actual_red_minus_blue=float(np.median(actual[...,0]-actual[...,2])),
            expected_red_minus_blue=float(np.median(desired[...,0]-desired[...,2])),
        )
        row["passed"] = max(row["off_mae"],row["on_mae"],row["response_mae"]) <= 3 and (
            signal <= 1 or .75 <= response <= 1.25)
        result[key] = row
    return result


def bench(snow, room, legacy, output):
    torch.set_num_threads(4)
    receipt = json.loads((room/"results.json").read_bytes())
    if not receipt["original_off_exact"] or receipt["protocol_sha256"] != digest(PROTOCOL):
        raise ValueError("The native target did not pass the unchanged-edit check")
    cases, original, reference = {}, {}, {}
    paths = {"snow":snow,"room":room}
    hashes = {"snow":SNOW_PNG,"room":{key:receipt["arms"][key]["sha256"] for key in ("off","on")}}
    shapes = {"snow":(1080,1440,3),"room":(682,1024,3)}
    for target, donor in (("snow","room"),("room","snow")):
        path = paths[target]/"off/render.png"
        original[target] = read_export(path, hashes[target]["off"], shapes[target])
        reference[target] = {role:Picture(paths[donor]/role/"render.png", hashes[donor][role])
                             for role in ("off","on")}
        cases[target] = Case(Picture(path,hashes[target]["off"]),reference[target],{})
    output.mkdir()
    all_exports = {}
    for version, factory in (("stable",stable),("13",research13)):
        root = output/version
        root.mkdir()
        with serving(factory(root/"session")) as server:
            all_exports[version] = export_cases(server,root,cases)
            record_routes(root/"session",all_exports[version])
    write_json(output/"exports.json",all_exports)

    legacy_room = np.asarray(Image.open(legacy).convert("RGB"))
    if tuple(legacy_room.shape) != shapes["room"]:
        raise ValueError("Unexpected legacy image shape")
    summary = {"cases":{}, "legacy_room_mae":float(np.abs(original["room"].astype(float)-legacy_room).mean()),
               "native_sha256":digest(room/"results.json"), "exports_sha256":digest(output/"exports.json"),
               "protocol_sha256":digest(PROTOCOL), "driver_sha256":digest(Path(__file__)), "strength":STRENGTH}
    areas = {"snow":BOXES, "room":json.loads(TARGET_ZONES.read_bytes())["rectangles"]}
    for target, case in cases.items():
        source = original[target]
        folder = output/target
        folder.mkdir()
        expected = finish_spatial(source,read_export(paths[target]/"on/render.png",hashes[target]["on"],source.shape),STRENGTH)
        expected_hash = save(folder/"expected.png",expected)
        views = {"target":{"original":source,"same effect":expected}}
        stats = {}
        for version, exports in all_exports.items():
            same = read_export(output/version/f"identity-{case.target.sha256}.png",
                               exports["identities"][case.target.sha256],source.shape)
            np.testing.assert_array_equal(source,same)
            frames = {role:read_export(output/version/"cases"/target/f"{role}.png",
                                       exports["outputs"][target][role]["output"],source.shape)
                      for role in ("off","on")}
            views[version] = frames
            stats[version] = checks(source,expected,frames["off"],frames["on"],areas[target])
            if version == "13":
                half = {role:finish_spatial(source,rgb,.5) for role,rgb in frames.items()}
                for role, rgb in half.items():
                    save(folder/f"half-{role}.png",rgb)
                views["13 half"] = half
                stats["13 half"] = checks(source,expected,half["off"],half["on"],areas[target])
        donor = next(key for key in cases if key != target)
        views["reference"] = {role:read_export(picture.path,picture.sha256,shapes[donor])
                              for role,picture in case.references.items()}
        summary["cases"][target] = dict(
            expected_sha256=expected_hash,same_exact=True,scores=stats,
            complete={key:all(row["passed"] for row in value.values()) for key,value in stats.items()},
            compare_sha256=panel(folder/"comparison.png",views),
        )
    write_json(output/"results.json",summary)


if __name__ == "__main__":
    parser = ArgumentParser(description=__doc__)
    cli = parser.add_subparsers(dest="action",required=True)
    first = cli.add_parser("native")
    for arg in ("source","donor","cli","output"):
        first.add_argument(arg,type=Path)
    first.add_argument("--reverse",action="store_true")
    second = cli.add_parser("bench")
    for arg in ("snow","room","legacy","output"):
        second.add_argument(arg,type=Path)
    args = vars(parser.parse_args())
    action = args.pop("action")
    {"native":native,"bench":bench}[action](**args)
