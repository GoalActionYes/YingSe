"""Change only the snow reference tone mapper and compare the same cross-scene target."""

from argparse import ArgumentParser
from hashlib import sha1
import json
from pathlib import Path
import re
from time import monotonic

import numpy as np
import torch

from probe_gros_local_editor_channel import serving
from probe_playraw_flash_room import XMP
from probe_playraw_snow_authored_warmth import CLI_SHA, DT, RAW, audit_sources, disable_added, gradient_match, render, write_json
from probe_snow_wheel_cross import TARGET_ZONES, checks, history
from probe_target_mirror_chroma import digest, panel
from probe_warmth_development_workbench import (
    Case, Picture, export_cases, read_export, record_routes, research13,
)


PROTOCOL = Path(__file__).parents[2]/"docs/research/2026-12-04-snow-display-mapper-protocol.md"
BASELINE = "3960cfdf1c429b2e374a42a505257e30aaa49ba1a035f82fed32e968994192bb"
TARGET = "6d333b864309dad727ae7eff1339393a92f41ab8674b2c0904d33d5386e67114"
ROLES = ("off","on")


def replace_mapper(snow, room):
    anchor, = (m[0] for m in re.finditer(rb"<rdf:li\s+[^>]*>", room)
               if b'darktable:operation="sigmoid"' in m[0] and b'darktable:num="8"' in m[0])
    agx, = (m[0] for m in re.finditer(rb"<rdf:li\s+[^>]*>", snow)
            if b'darktable:operation="agx"' in m[0] and b'darktable:num="16"' in m[0])
    if b'darktable:enabled="1"' not in agx or b'darktable:enabled="1"' not in anchor:
        raise ValueError("Expected the original active tone mappers")
    modified_agx = agx.replace(b'darktable:enabled="1"', b'darktable:enabled="0"')
    sigmoid = anchor.replace(b'darktable:num="8"', b'darktable:num="24"')
    result = snow.replace(agx,modified_agx,1).replace(b'darktable:history_end="24"',b'darktable:history_end="25"',1)
    boundary = b'</rdf:Seq>\n   </darktable:history>'
    if result.count(boundary) != 1:
        raise ValueError("Unexpected snow profile history boundary")
    result = result.replace(boundary,sigmoid+b"\n    "+boundary)
    before = [dict(entry.attrib) for entry in history(snow)]
    before[16][DT+"enabled"] = "0"
    sig = dict(history(room)[8].attrib)
    sig[DT+"num"] = "24"
    if [entry.attrib for entry in history(result)] != before+[sig]:
        raise ValueError("Unexpected edit beyond the two tone mappers")
    return result


def endpoint_counts(before, after):
    valid = ((before >= 16)&(before <= 239)).all(axis=-1)
    count = int(valid.sum())
    new = int((valid&((after == 0)|(after == 255)).any(axis=-1)).sum())
    return dict(valid=count,new=new,fraction=new/count)


def native(source, room, cli, archived, output, reverse):
    files, _, _ = audit_sources(source)
    raw = source/"published.orf"
    data = raw.read_bytes()
    if (len(data),sha1(data).hexdigest()) != RAW or digest(cli) != CLI_SHA or digest(room) != XMP:
        raise ValueError("Changed native input identity")
    profiles = {key:replace_mapper(data,room.read_bytes()) for key,data in
                zip(ROLES,(disable_added(files["warm.xmp"])[0],files["warm.xmp"]),strict=True)}
    if sum(x!=y for x,y in zip(*profiles.values(),strict=True)) != 1:
        raise ValueError("The snow color switch changed more than the original enable byte")
    archive = json.loads((archived/"results.json").read_bytes())
    output.mkdir()
    start = monotonic()
    images, exports = {}, {}
    for key in reversed(ROLES) if reverse else ROLES:
        folder = output/key
        rgb, record = render(raw,cli,folder,profiles[key],start+180,opencl=True,shared_cache=output/"cache")
        lines = (folder/"editor.log").read_text(encoding="utf-8",errors="replace").splitlines()
        modules = [m[1] for line in lines
                   if (m := re.search(r"\bprocess(?:\s+tiling)?\s+(?:CL\d+|CPU) \[export\]\s+(\S+)",line))]
        if "agx" in modules or "sigmoid" not in modules or modules.count("colorbalancergb.1") != int(key=="on"):
            raise ValueError(f"Unexpected native mapper or single-edit switch: {modules}")
        if key=="on" and modules.index("colorbalancergb.1") >= modules.index("sigmoid"):
            raise ValueError("The native edit must precede the tone mapper")
        images[key] = rgb
        exports[key] = dict(record, settings_sha256=digest(folder/"settings.xmp"),modules=modules)
        print(key,record["pixels_sha256"],flush=True)
    prior = {key:read_export(archived/key/"render.png",archive["exports"][key]["sha256"],images[key].shape)
             for key in ROLES}
    geometry = gradient_match(prior["off"],images["off"])
    endpoints = {key:endpoint_counts(prior[key],images[key]) for key in ROLES}
    write_json(output/"results.json",dict(exports=exports,geometry=geometry,endpoints=endpoints,
                                           native_switch=endpoint_counts(images["off"],images["on"]),
                                           valid=geometry["gradient"]>=.95
                                           and all(row["fraction"]<=.02 for row in endpoints.values()),
                                           protocol_sha256=digest(PROTOCOL)))


def bench(native, room, prior, output):
    torch.set_num_threads(4)
    if digest(room/"results.json") != TARGET or digest(prior/"results.json") != BASELINE:
        raise ValueError("Unrecognized target or normal-workbench baseline")
    record = json.loads((native/"results.json").read_bytes())
    if record["protocol_sha256"]!=digest(PROTOCOL):
        raise ValueError("Reference preparation does not match the frozen experiment")
    shape = (682,1024,3)
    target_hash = json.loads((room/"results.json").read_bytes())["arms"]["off"]["sha256"]
    target = Picture(room/"off/render.png",target_hash)
    references = {key:Picture(native/key/"render.png",record["exports"][key]["sha256"]) for key in ROLES}
    output.mkdir()
    normal = output/"13"
    normal.mkdir()
    with serving(research13(normal/"session")) as server:
        receipt = export_cases(server,normal,{"room":Case(target,references,{})})
        record_routes(normal/"session",receipt)
    write_json(output/"exports.json",receipt)

    original = read_export(target.path,target.sha256,shape)
    same = read_export(normal/f"identity-{target.sha256}.png",receipt["identities"][target.sha256],shape)
    np.testing.assert_array_equal(original,same)
    previous = json.loads((prior/"results.json").read_bytes())
    goal = read_export(prior/"room/expected.png",previous["cases"]["room"]["expected_sha256"],shape)
    old = json.loads((prior/"exports.json").read_bytes())["13"]["outputs"]["room"]
    updated = receipt["outputs"]["room"]
    before = {key:read_export(prior/"13"/"cases"/"room"/f"{key}.png",old[key]["output"],shape) for key in ROLES}
    after = {key:read_export(normal/"cases"/"room"/f"{key}.png",updated[key]["output"],shape) for key in ROLES}
    areas = json.loads(TARGET_ZONES.read_bytes())["rectangles"]
    base = checks(original,goal,before["off"],before["on"],areas)
    assert base == previous["cases"]["room"]["scores"]["13"]
    candidate = checks(original,goal,after["off"],after["on"],areas)
    primary = ("wanted","opposite_wall","cheek")
    other_regressed = [f"{zone}/{field}" for zone,row in candidate.items() if zone not in primary
                       for field in ("off_mae","on_mae") if row[field]>base[zone][field]+1]
    passed = record["valid"] and all(candidate[zone]["passed"] and not base[zone]["passed"] for zone in primary)
    board = panel(output/"comparison.png",{"target":{"original":original,"same effect":goal},
                                            "AgX reference output":before,"Sigmoid reference output":after})
    write_json(output/"results.json",dict(
        old=base,new=candidate,compare_sha256=board,reference_admitted=record["valid"],
        same_exact=True, other_regressed=other_regressed, passed=passed and not other_regressed,
        exports_sha256=digest(output/"exports.json"),protocol_sha256=digest(PROTOCOL),
        driver_sha256=digest(Path(__file__)),
    ))


if __name__ == "__main__":
    parser = ArgumentParser(description=__doc__)
    sub = parser.add_subparsers(dest="mode",required=True)
    prepare = sub.add_parser("native")
    for arg in ("source","room","cli","archived","output"):
        prepare.add_argument(arg,type=Path)
    prepare.add_argument("--reverse",action="store_true")
    compare = sub.add_parser("bench")
    for arg in ("native","room","prior","output"):
        compare.add_argument(arg,type=Path)
    arguments = vars(parser.parse_args())
    action = arguments.pop("mode")
    {"native":native,"bench":bench}[action](**arguments)
