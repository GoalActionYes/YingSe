"""Check one embedded, unmasked color-wheel operation on ordinary SDR targets."""
from argparse import ArgumentParser
from hashlib import sha256
from io import BytesIO
import os
from pathlib import Path
import re
import struct
from time import monotonic
from xml.etree import ElementTree

import numpy as np
from PIL import Image
from scipy.interpolate import RegularGridInterpolator

from audit_playraw_sky_xmp import DT, RDF, payload
from audit_variable_lighting_author_warmth import standard_xmp
from probe_global_warm_light_look_overlap import cohorts
from probe_gros_local_editor_channel import serving
from probe_playraw_mixed_light_cross_editor import INPUTS, REGIONS_SHA, default_states
from probe_playraw_mixed_light_skin import export as editor_export
from probe_playraw_snow_authored_warmth import INPUTS as SNOW
from probe_target_mirror_chroma import STRENGTH, checked_json, digest, json_to, panel, save
from probe_warmth_development_workbench import (
    Case, Picture, export_cases, read_export, record_routes, research13,
)
from spatial_render import finish_spatial


LEVELS = np.rint(np.linspace(0, 255, 17)).astype(np.uint8)
PARAMS = np.zeros(32, dtype=np.float32)
PARAMS[[12, 14]] = 1
PARAMS[[28, 30]] = .1845
WHEELS = (1, 2, 4, 5)
FORMAT = "<32fI"
BUDGET = 360
ROLES = ("technical", "warm")


def eligible(jpeg):
    try:
        packet, start, end = standard_xmp(jpeg)
    except ValueError:
        return None, None
    doc = ElementTree.fromstring(packet.rstrip(b"\0"))
    groups = [node for node in doc.iter(RDF + "Description") if DT + "history_end" in node.attrib]
    if len(groups) != 1 or any("HasExtendedXMP" in key for node in doc.iter() for key in node.attrib):
        return None, (start, end)
    desc, = groups
    history_end = int(desc.attrib[DT + "history_end"])
    active = {}
    for row in desc.findall(f"./{DT}history/{RDF}Seq/{RDF}li"):
        fields = {name.removeprefix(DT): value for name, value in row.attrib.items()}
        if fields["operation"] == "colorbalancergb" and int(fields["num"]) < history_end:
            active[fields["multi_priority"]] = fields
    matches = []
    for key, row in active.items():
        if (row["enabled"], row["modversion"], row["blendop_version"]) != ("1", "5", "14"):
            continue
        parameters = payload(row["params"])
        blending = payload(row["blendop_params"])
        if len(parameters) != struct.calcsize(FORMAT) or len(blending) != 420 or any(blending[:4]):
            continue
        *values, saturation_mode = struct.unpack(FORMAT, parameters)
        values = np.array(values, dtype=np.float32)
        if saturation_mode != 1 or not np.isfinite(values).all():
            continue
        fixed = np.ones(len(values), dtype=bool)
        fixed[list(WHEELS)] = False
        if not np.array_equal(values[fixed], PARAMS[fixed]):
            continue
        c, h = values[[1, 4]], values[[2, 5]]
        if not (c > 0).any() or (c < 0).any() or (c > 1).any() or (h < 0).any() or (h > 360).any():
            continue
        matches.append(dict(instance=key, step=int(row["num"]), params=parameters.hex(),
                            encoded=sha256(parameters).hexdigest(), shadow=c[0].item(), middle=c[1].item(),
                            hues=h.tolist()))
    return (matches[0] if len(matches) == 1 else None), (start, end)


def pixels(jpeg):
    with Image.open(BytesIO(jpeg)) as source:
        if source.format != "JPEG":
            raise ValueError("Expected JPEG reference")
        return np.array(source.convert("RGB"))


def external_references(base):
    directory = base / "playraw-snow-authored-warmth-source"
    files = {role: directory / f"{role}.jpg" for role in ROLES}
    data = {role: path.read_bytes() for role, path in files.items()}
    for role, raw in data.items():
        size, checksum = SNOW[f"{role}.jpg"]
        if len(raw) != size or sha256(raw).hexdigest() != checksum:
            raise ValueError("Unexpected reference file")
    warm, bounds = eligible(data["warm"])
    if warm is None or eligible(data["technical"])[0] is not None:
        raise ValueError("Published reference no longer qualifies under the fixed rules")
    start, end = bounds
    after = data["warm"]
    without = after[:start] + after[end:]
    np.testing.assert_array_equal(pixels(without), pixels(after))
    if eligible(without)[0] is not None:
        raise ValueError("Stripped JPEG did not fall back")
    original = data["technical"]
    _, (before_start, before_end) = eligible(original)
    swapped = original[:before_start] + after[start:end] + original[before_end:]
    np.testing.assert_array_equal(pixels(swapped), pixels(original))
    copied, _ = eligible(swapped)
    if copied is None or copied["encoded"] != warm["encoded"]:
        raise ValueError("Expected structurally eligible but stale XMP counterexample")
    return files, warm, dict(warm=True, technical=False, stripped=False,
                             metadata_swapped_eligible=True, swapped_rgb_sha256=sha256(pixels(swapped).tobytes()).hexdigest())


def states(base, operation):
    name, expected = INPUTS["author"]
    template = base / name
    if digest(template) != expected:
        raise ValueError("Previously verified minimal sidecar template changed")
    disabled, _ = default_states(template.read_bytes())
    edited, count = re.subn(rb'darktable:params="[^"]+"',
                            b'darktable:params="' + operation["params"].encode("ascii") + b'"', disabled)
    if count != 1:
        raise ValueError("Expected one compatible editor instance")
    enabled = edited.replace(b'darktable:enabled="0"', b'darktable:enabled="1"')
    if sum(a != b for a, b in zip(edited, enabled, strict=True)) != 1:
        raise ValueError("Toggling the standalone operation should change one byte")
    return edited, enabled


def atlas():
    colors = np.stack(np.meshgrid(LEVELS, LEVELS, LEVELS, indexing="ij"), axis=-1).reshape(-1,3)
    width = 70
    rows = (len(colors)+width-1)//width
    padded = np.zeros((rows*width, 3), dtype=np.uint8)
    padded[:len(colors)] = colors
    frame = np.repeat(np.repeat(padded.reshape(rows,width,3),8,axis=0),8,axis=1)
    return colors, frame


def exported(cli, settings, picture, source, folder):
    folder.mkdir()
    outputs = []
    for label, setting in zip(("off", "on"), settings, strict=True):
        sidecar = folder / f"{label}.xmp"
        sidecar.write_bytes(setting)
        env = {name: value for name, value in os.environ.items() if name != "OMP_NUM_THREADS"}
        result = editor_export(cli, source, sidecar, folder, label, False, env=env)
        with Image.open(result) as image:
            if (image.mode != "RGB" or image.size != picture.shape[1::-1] or not image.info.get("icc_profile")
                    or tuple(image.tag_v2[258]) != (8,8,8)):
                raise ValueError("Native editor output geometry or encoding changed")
            outputs.append(np.array(image))
    off, on = outputs
    both = ((picture >= 16) & (picture <= 239)).all(-1)
    newly_clipped = ((on == 0) | (on == 255)).any(-1) & ((off > 0) & (off < 255)).all(-1)
    clip = float(np.count_nonzero(newly_clipped & both) / np.count_nonzero(both))
    error = float(np.abs(off.astype(np.int16) - picture).mean())
    return outputs, dict(off_to_original_mae=error, interior_clip=clip, accepted=error <= 1 and clip <= .02,
                         shape=list(off.shape), png={label: save(folder / f"{label}.png", rgb)
                                                     for label, rgb in zip(("off","on"), outputs, strict=True)})


def chart_interp(colors, outputs):
    samples = [image[4::8,4::8].reshape(-1,3)[:len(colors)] for image in outputs]
    delta = (samples[1].astype(np.int16)-samples[0]).reshape(17,17,17,3)
    axes = (LEVELS.astype(float),)*3
    return RegularGridInterpolator(axes, delta, bounds_error=True), sha256(delta.tobytes()).hexdigest()


def merge(target, increment):
    end = np.rint(np.clip(target.astype(float)+increment,0,255)).astype(np.uint8)
    return finish_spatial(target, end, STRENGTH)


def compare(target, expected, visible, regions):
    rows = {}
    for name, area in regions.items():
        source = target[area].astype(np.int16)
        want = expected[area].astype(np.int16)-source
        actual = visible[area].astype(np.int16)-source
        distance = float(np.abs(actual-want).mean())
        intended = float(np.abs(want).mean())
        energy = np.square(want.astype(float)).sum()
        projection = float(np.sum(want.astype(float)*actual)/energy) if energy else None
        rows[name] = dict(error=distance, intended=intended, projection=projection,
                          passed=distance <= 3 and (intended <= 1 or .75 <= projection <= 1.25))
    return rows


def cohort(base):
    _, _, gros, areas, _ = cohorts(base)["gros"]
    name, checksum = INPUTS["legacy"]
    cuckoo = read_export(base / name, checksum, (683,1024,3))
    previous = Path(__file__).with_name("darktable-cuckoo-legacy-regions.json")
    boxes = checked_json(previous, REGIONS_SHA)
    masks = {"whole": np.ones(cuckoo.shape[:2], bool)}
    for name, (x0,y0,x1,y1) in boxes.items():
        region = np.zeros(cuckoo.shape[:2], bool)
        region[y0:y1,x0:x1] = True
        masks[name] = region
    return {"gros": (gros, areas), "cuckoo": (cuckoo, masks)}


def run(base, out):
    start = monotonic()
    if not base.as_posix().isascii() or not out.as_posix().isascii():
        raise ValueError("Use a mapped ASCII path with the frozen editor runtime")
    files, operation, gates = external_references(base)
    sidecars = states(base, operation)
    path, known = INPUTS["cli"]
    cli = base / path
    if digest(cli) != known:
        raise ValueError("Frozen editor identity changed")
    out.mkdir()
    colors, chart = atlas()
    chart_path = out / "chart.png"
    save(chart_path, chart)
    outputs, input_gate = exported(cli, sidecars, chart, chart_path, out/"chart")
    results = dict(references={role:digest(path) for role,path in files.items()}, admitted=gates,
                   operation={key:value for key,value in operation.items() if key!="params"},
                   library=known, atlas=input_gate, cases={})
    if input_gate["accepted"]:
        interpolate, results["table"] = chart_interp(colors, outputs)
        cases, fixtures = {}, cohort(base)
        for name, (target, masks) in fixtures.items():
            source = out/f"{name}.png"
            picture = Picture(source, save(source,target))
            frames, qualification = exported(cli,sidecars,target,source,out/name)
            differences = frames[1].astype(np.int16)-frames[0]
            print(name, qualification["accepted"], flush=True)
            record = {"native": qualification}
            if qualification["accepted"]:
                expected = merge(target, differences)
                candidate = merge(target, interpolate(target))
                record.update(candidate=save(out/name/"study.png",candidate),
                              expected=save(out/name/"expected.png",expected),
                              scores=compare(target,expected,candidate,masks))
                cases[name] = Case(picture,{role:Picture(file,digest(file)) for role,file in files.items()},{})
            results["cases"][name] = record
        if cases:
            workbench = out/"13"
            workbench.mkdir()
            with serving(research13(workbench/"session")) as server:
                exports = export_cases(server,workbench,cases)
                record_routes(workbench/"session",exports)
            for name, case in cases.items():
                target, areas = fixtures[name]
                local = results["cases"][name]
                path = out/name
                expected = read_export(path/"expected.png",local["expected"],target.shape)
                candidate = read_export(path/"study.png",local["candidate"],target.shape)
                base = {role:read_export(workbench/"cases"/name/f"{role}.png",
                                          exports["outputs"][name][role]["output"],target.shape) for role in ROLES}
                local["baseline"]=compare(target,expected,base["warm"],areas)
                local["board"]=panel(path/"comparison.png",{
                    "target":{"original":target,"explicit edit":expected},
                    "13":base,"study":{"lookup":candidate},
                })
            results["exports"] = exports
    else:
        print("Atlas rejected in actual editor preflight", input_gate, flush=True)
    if monotonic() - start > BUDGET:
        raise TimeoutError("Exceeded the fixed machine budget")
    script=Path(__file__)
    results["script"]=digest(script)
    results["protocol"]=digest(script.with_name("embedded-color-wheel-replay-protocol.md"))
    json_to(out/"results.json",results)


if __name__ == "__main__":
    parser=ArgumentParser(description=__doc__)
    for name in ("base","out"):
        parser.add_argument(name,type=Path)
    args=parser.parse_args()
    started=monotonic()
    run(args.base.absolute(),args.out.absolute())
    print(f"Elapsed: {monotonic()-started:.2f} seconds")
