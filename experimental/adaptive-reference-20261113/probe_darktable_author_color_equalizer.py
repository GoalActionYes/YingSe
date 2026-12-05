"""Isolate two published color equalizer edits and compare their real-photo transfer."""

from argparse import ArgumentParser
import json
from pathlib import Path
import re
from time import monotonic
from xml.etree import ElementTree as ET
from zipfile import ZipFile

import numpy as np
import torch

from audit_playraw_sky_xmp import DT, payload
from probe_commons_authored_portrait_replay import admit, fit_replay, render_replay
from probe_darktable_author_wheel_portability import HOME_SHA, REGION_FILE
from probe_darktable_embedded_history_replay import CLI_SHAS, render
from probe_darktable_info_balance import attribute, output_metrics
from probe_gros_local_editor_channel import serving
from probe_rawmakase_warm_portraits import areas_for
from probe_target_mirror_chroma import digest, panel, save
from probe_warmth_development_workbench import Case, Picture, STRENGTH, export_cases, read_export
from probe_warmth_development_workbench import research13, stable
from render_rawtherapee_sky_pair import check
from spatial_render import finish_spatial


PROTOCOL = Path(__file__).with_name("darktable-author-color-equalizer-protocol.md")
SOURCES = {
    "DSC09067": ("5ee3bc882dfbbd7756de880982fa4ccd26820dec06154e86d1f87714b94990b9", 26686592, 68746),
    "DSC01834-2": ("bba76df6d99cc6f6bba9c3319626014b72346f3dd9aff4c4f470a9c8261ad98a", 25133056, 23422),
}
NAMES = ("first", "second")


def module(packet):
    xml = ET.fromstring(packet)
    end, = [int(node.attrib[DT+"history_end"]) for node in xml.iter() if DT+"history_end" in node.attrib]
    rows = [node.attrib for node in xml.iter() if node.get(DT+"operation") == "colorequal"
            and int(node.get(DT+"num")) < end]
    if not rows or {row[DT+"multi_priority"] for row in rows} != {"0"}:
        raise ValueError("Ambiguous equalizer history")
    latest = max(rows, key=lambda row: int(row[DT+"num"]))
    params = payload(latest[DT+"params"])
    blend = payload(latest[DT+"blendop_params"])
    if (latest[DT+"modversion"], latest[DT+"blendop_version"], len(params), len(blend), blend[:4]) != (
            "4", "14", 128, 420, bytes(4)):
        raise ValueError("Unexpected format or a masked equalizer")
    token = f'darktable:num="{latest[DT+"num"]}"'.encode()
    tag, = [piece for piece in re.findall(rb"<rdf:li\b[^>]*>", packet, re.DOTALL)
            if token in piece and b'darktable:operation="colorequal"' in piece]
    return tag, params, blend, dict(entries=len(rows), final_num=int(latest[DT+"num"]),
                                   final_enabled=latest[DT+"enabled"] == "1")


def switched(packet, tag, enabled, replacement=None):
    updated = attribute(tag, "enabled", b"1" if enabled else b"0")
    if replacement is not None:
        params, blend = replacement
        updated = attribute(updated, "params", params.hex().encode())
        updated = attribute(updated, "blendop_params", blend.hex().encode())
    return packet.replace(tag, updated, 1)


def preset(params, blend, enabled):
    return f"""<?xml version="1.0" encoding="UTF-8"?>
<x:xmpmeta xmlns:x="adobe:ns:meta/">
 <rdf:RDF xmlns:rdf="http://www.w3.org/1999/02/22-rdf-syntax-ns#">
  <rdf:Description rdf:about="" xmlns:darktable="http://darktable.sf.net/"
    darktable:xmp_version="5" darktable:history_end="1" darktable:iop_order_version="2">
   <darktable:history><rdf:Seq><rdf:li darktable:num="0" darktable:operation="colorequal"
     darktable:modversion="4" darktable:enabled="{int(enabled)}" darktable:params="{params.hex()}"
     darktable:blendop_version="14" darktable:blendop_params="{blend.hex()}"
     darktable:multi_priority="0" darktable:multi_name="" /></rdf:Seq></darktable:history>
  </rdf:Description>
 </rdf:RDF>
</x:xmpmeta>""".encode("ascii")


def collect(source, work, name):
    sha, raw_size, xmp_size = SOURCES[name]
    archive = source / f"{name}.zip"
    member = f"{name}.ARW"
    check(archive, sha)
    with ZipFile(archive) as handle:
        if {item.filename: item.file_size for item in handle.infolist()} != {
                member: raw_size, f"{member}.xmp": xmp_size}:
            raise ValueError("Unexpected published archive contents")
        raw = work / member
        raw.write_bytes(handle.read(member))
        return raw, handle.read(f"{member}.xmp")


def native_inputs(base, source, cli, out, reverse):
    staging = out / "raw"
    staging.mkdir()
    inputs = {key: collect(source, staging, member) for key, member in zip(NAMES, SOURCES, strict=True)}
    rows = {key: module(value[1]) for key, value in inputs.items()}
    home = base / "pixls-creator-gold200-source-a/home.ARW"
    check(home, HOME_SHA)
    settings = {"home-off": (home, preset(*rows[NAMES[0]][1:3], False))}
    for key, donor in zip(NAMES, reversed(NAMES), strict=True):
        raw, packet = inputs[key]
        tag = rows[key][0]
        settings[f"{key}-off"] = (raw, switched(packet, tag, False))
        settings[f"{key}-on"] = (raw, switched(packet, tag, True))
        settings[f"{key}-from-{donor}"] = (raw, switched(packet, tag, True, rows[donor][1:3]))
        settings[f"home-from-{key}"] = (home, preset(*rows[key][1:3], True))
    folder = out / "native"
    folder.mkdir()
    images, proofs = {}, {}
    for role in sorted(settings, reverse=reverse):
        frame, receipt = render(cli, *settings[role], folder / role)
        if frame is None:
            raise RuntimeError(f"Native render failed for {role}: {receipt['exit_code']}")
        log = (folder / role / "cli.log").read_text(encoding="utf-8", errors="replace")
        active = bool(re.search(r"process\s+CPU \[export\]\s+colorequal\b", log))
        if active == role.endswith("-off"):
            raise ValueError(f"Unconfirmed module state in {role}")
        images[role] = frame
        proofs[role] = dict(receipt, module_active=active, sha256=save(folder / f"{role}.png", frame))
        print("native", role, frame.shape, flush=True)
    return images, proofs, {key: rows[key][3] for key in rows}


def run(base, source, cli, out, reverse):
    start = monotonic()
    if not all(path.is_absolute() and str(path).isascii() for path in (base, source, cli, out)):
        raise ValueError("Use absolute ASCII paths for darktable")
    check(cli, CLI_SHAS["5.6.2"])
    torch.set_num_threads(4)
    out.mkdir()
    images, proofs, history = native_inputs(base, source, cli, out, reverse)
    pairs = {f"{target}-from-{ref}": (target, ref) for target, ref in zip(NAMES, reversed(NAMES), strict=True)}
    pairs.update({f"home-from-{ref}": ("home", ref) for ref in NAMES})
    pairs = dict(sorted(pairs.items(), reverse=reverse))
    geometry = {role: admit(images[f"{target}-off"], images[role])
                for role,(target, _) in pairs.items()}
    paired_fits = {}
    for ref in NAMES:
        before, edited = (images[f"{ref}-{state}"] for state in ("off", "on"))
        geometry[f"{ref}-on"] = admit(before, edited)
        if geometry[f"{ref}-on"][1]:
            paired_fits[ref] = fit_replay(before, edited)
    if not all(ok for _, ok in geometry.values()):
        raise ValueError("Native edited views did not preserve their original coordinates")

    def picture(role):
        return Picture(out / "native" / f"{role}.png", proofs[role]["sha256"])

    cases = {key: Case(picture(f"{target}-off"),
                       {state: picture(f"{ref}-{state}") for state in ("off", "on")}, {})
             for key, (target, ref) in pairs.items()}
    exports = {}
    for version, factory in (("stable", stable), ("13", research13)):
        with serving(factory(out / version / "session")) as server:
            exports[version] = export_cases(server, out / version, cases)

    boards, scores = {}, {}
    for key, (target, ref) in pairs.items():
        original = images[f"{target}-off"]
        expected = finish_spatial(original, images[key], STRENGTH)
        change = np.abs(expected.astype(np.int16)-original).mean(axis=-1)
        regions = areas_for(original, json.loads(REGION_FILE.read_bytes())["home"] if target == "home" else {})
        regions.update(edited=change >= 3, preserved=change <= 1)
        readback = {}
        for version, receipt in exports.items():
            media = cases[key].target.sha256
            anchor = read_export(out / version / f"identity-{media}.png", receipt["identities"][media], original.shape)
            np.testing.assert_array_equal(anchor, original)
            readback[version] = {
                state: read_export(out / version / "cases" / key / f"{state}.png", entry["output"], original.shape)
                for state, entry in receipt["outputs"][key].items()}
        readback["half"] = {state: finish_spatial(original, frame, .5) for state, frame in readback["13"].items()}
        mapping, fit = paired_fits[ref]
        output_dir = out / "comparisons" / key
        output_dir.mkdir(parents=True)
        boards[key] = dict(reference=images[f"{ref}-on"], target=original, normal=readback["13"]["on"])
        if mapping is not None:
            paired = render_replay(original, mapping)
            readback["paired"] = {"off": original, "on": paired}
            boards[key]["paired"] = paired
        boards[key]["native"] = expected
        metrics = {version: output_metrics(original, expected, frames, regions) for version, frames in readback.items()}
        scores[key] = dict(fit=fit, metrics=metrics, edit_pixels=int(regions["edited"].sum()),
                           preserved_pixels=int(regions["preserved"].sum()),
                           scored_edit=bool(regions["edited"].sum() >= 64),
                           expected=save(output_dir / "expected.png", expected),
                           half={state: save(output_dir / f"half-{state}.png", frame)
                                 for state, frame in readback["half"].items()})
        if mapping is not None:
            scores[key]["paired_sha"] = save(output_dir / "paired.png", readback["paired"]["on"])
    board = panel(out / "compare.png", dict(sorted(boards.items())))
    receipt = dict(protocol=digest(PROTOCOL), native=proofs, geometry=geometry, history=history, scores=scores,
                   compare_sha256=board)
    (out / "results.json").write_text(json.dumps(receipt, sort_keys=True, indent=2, allow_nan=False) + "\n",
                                     encoding="utf-8")
    for key,value in sorted(scores.items()):
        print(key, value["edit_pixels"], {arm: result["joint"] for arm,result in value["metrics"].items()}, flush=True)
    duration = monotonic() - start
    print(f"Trial {duration:.2f}s", flush=True)
    if duration > 480:
        raise TimeoutError("Fixed development budget exceeded")


if __name__ == "__main__":
    parser = ArgumentParser(description=__doc__)
    for name in ("base", "source", "cli", "out"):
        parser.add_argument(name, type=Path)
    parser.add_argument("--reverse", action="store_true")
    run(**vars(parser.parse_args()))
