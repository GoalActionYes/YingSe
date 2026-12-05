"""Render a published global color module on two other capture sources."""

from argparse import ArgumentParser
import json
from pathlib import Path
import re
from time import monotonic
from xml.etree import ElementTree as ET
from zipfile import ZipFile

import numpy as np
import torch

from audit_variable_lighting_author_warmth import payload
from probe_commons_authored_portrait_replay import admit, regions, replay
from probe_darktable_author_wheel_portability import DT, HOME_SHA, checked_render, standalone
from probe_darktable_embedded_history_replay import CLI_SHAS
from probe_gros_local_editor_channel import serving
from probe_lutbench_shared_look_coverage import measure
from probe_signature_portrait_opposed_grades import passed_image
from probe_target_mirror_chroma import digest, panel, save
from probe_warmth_development_workbench import CHECKPOINT, STRENGTH, Case, Picture, export_cases, read_export
from probe_warmth_development_workbench import research13, stable
from render_rawtherapee_sky_pair import check
from segment import Segmenter
from spatial_render import finish_spatial


ARCHIVES = {
    "olympus": ("aef3f6d021f8955e9857bc88ff90815d268d166b6a241636b20c9689b6253cf3",
                "darktable.info sample - 09.ORF", 13958476, 10127),
    "sony": ("dbb4fbcaba135af8a7c1fd10fc707ed86db5d0d26c9cdebb574b83bc4e020ef7",
             "DSC02775.ARW", 26682496, 26989),
}
PROTOCOL = Path(__file__).with_name("darktable-info-balance-protocol.md")


def inputs(source, output, name):
    archive_sha, raw_name, raw_size, xmp_size = ARCHIVES[name]
    archive = source / f"{name}.zip"
    check(archive, archive_sha)
    with ZipFile(archive) as handle:
        xmp_name = raw_name + ".xmp"
        members = {member.filename: member.file_size for member in handle.infolist()}
        if members != {raw_name: raw_size, xmp_name: xmp_size}:
            raise ValueError(f"Unexpected archive contents: {name}")
        target = output / name / raw_name
        target.parent.mkdir(parents=True)
        target.write_bytes(handle.read(raw_name))
        settings = handle.read(xmp_name)
    return target, settings


def recorded_operation(settings):
    doc = ET.fromstring(settings)
    ends = [int(node.get(DT + "history_end")) for node in doc.iter()
            if node.get(DT + "history_end") is not None]
    if len(ends) != 1:
        raise ValueError("Expected one effective history")
    history = sorted((element.attrib for element in doc.iter()
                      if element.get(DT + "operation") == "colorbalancergb"
                      and int(element.get(DT + "num")) < ends[0]), key=lambda row: int(row[DT + "num"]))
    rows = []
    for row in history:
        params, blend = [payload(row[DT + key]) for key in ("params", "blendop_params")]
        if (row[DT + "modversion"], row[DT + "blendop_version"], len(params), len(blend)) != ("5", "14", 132, 420):
            raise ValueError("Changed color module format")
        rows.append((row, params, blend))
    if not rows or any(params != rows[-1][1] or blend != rows[-1][2]
                       or row[DT + "multi_priority"] != "0" for row, params, blend in rows):
        raise ValueError("Ambiguous color balance history")
    last, params, blend = rows[-1]
    history_number = last[DT + "num"]
    token = f'darktable:num="{history_number}"'.encode("ascii")
    tags = [tag for tag in re.findall(rb"<rdf:li\b[^>]*>", settings, re.DOTALL)
            if token in tag and b'darktable:operation="colorbalancergb"' in tag]
    if len(tags) != 1:
        raise ValueError("History item tag not unique")
    return tags[0], params, blend, [dict(num=int(row[DT+"num"]), active=row[DT+"enabled"]=="1")
                                   for row, _, _ in rows]


def attribute(tag, name, value):
    prefix = f'darktable:{name}="'.encode("ascii")
    result, count = re.subn(rb'\b' + prefix + rb'[^"]+"', lambda _: prefix + value + b'"', tag)
    if count != 1:
        raise ValueError(f"Unexpected history attribute {name}")
    return result


def modified(settings, tag, enabled, donor=None):
    stage = attribute(tag, "enabled", str(int(enabled)).encode("ascii"))
    if donor is not None:
        params, blend = donor
        stage = attribute(stage, "params", params.hex().encode("ascii"))
        stage = attribute(stage, "blendop_params", blend.hex().encode("ascii"))
    return settings.replace(tag, stage, 1)


def native_pass(base, path, cli, source, reverse):
    archives = {name: inputs(source, path / "raw", name) for name in ARCHIVES}
    metadata = {}
    modules = {}
    for name, (raw, packet) in archives.items():
        tag, params, blend, edits = recorded_operation(packet)
        modules[name] = tag, params, blend
        metadata[name] = dict(archive=ARCHIVES[name][0], raw_sha256=digest(raw), blend_prefix=blend[:4].hex(),
                              source_history=edits, masked=blend[:4] != bytes(4))
    donor = modules["olympus"][1:]
    if metadata["olympus"]["masked"] or not metadata["sony"]["masked"]:
        raise ValueError("The proposed global and masked controls changed")
    home = base / "pixls-creator-gold200-source-a/home.ARW"
    check(home, HOME_SHA)
    profiles = {}
    for name, (raw, packet) in archives.items():
        tag = modules[name][0]
        profiles[f"{name}-own-off"] = (raw, modified(packet, tag, False))
        profiles[f"{name}-own-on"] = (raw, modified(packet, tag, True))
    raw, packet = archives["sony"]
    profiles["sony-cross-on"] = (raw, modified(packet, modules["sony"][0], True, donor))
    for flag, label in ((False, "off"), (True, "on")):
        profiles[f"portrait-cross-{label}"] = (home, standalone(*donor, flag))

    rendered, receipts = {}, {}
    folder = path / "native"
    folder.mkdir()
    for key in sorted(profiles, reverse=reverse):
        rendered[key] = checked_render(cli, *profiles[key], folder, key, receipts)
        print(f"native {key} {rendered[key].shape}", flush=True)
    returning = {"olympus": ("olympus-own-off", "olympus-own-on"),
                 "sony-masked": ("sony-own-off", "sony-own-on"),
                 "sony-cross": ("sony-own-off", "sony-cross-on"),
                 "portrait-cross": ("portrait-cross-off", "portrait-cross-on")}
    layout = {name: admit(rendered[off], rendered[on]) for name, (off, on) in returning.items()}
    return rendered, receipts, metadata, layout


def output_metrics(original, expected, frames, masks):
    off, on = frames["off"], frames["on"]
    results = {"off": {k: measure(off, original, original, v) for k, v in masks.items()},
               "on": {k: measure(on, original, expected, v) for k, v in masks.items()},
               "response": {k: measure(on, original, expected, v, before=off) for k, v in masks.items()}}
    available = {k for k, row in results["on"].items() if row["available"]}
    passes = {key: passed_image({k: row for k, row in section.items() if k in available})
              for key, section in results.items()}
    return dict(results=results, passing_regions=sorted(available),
                joint=bool(available) and all(passes.values()))


def compare(path, native, receipts, layout, reverse):
    folder = path / "native"
    def image(role):
        return Picture(folder / f"{role}.png", receipts[role]["png_sha256"])

    targets = {"sony": ("sony-own-off", "sony-cross-on"), "portrait": ("portrait-cross-off", "portrait-cross-on")}
    variants = {role: image("olympus-own-" + role) for role in ("off", "on")}
    cases = {name: Case(image(targets[name][0]), variants, {}) for name in sorted(targets, reverse=reverse)}
    records = {}
    for name, factory in (("stable", stable), ("13", research13)):
        with serving(factory(path / name / "session")) as server:
            records[name] = export_cases(server, path / name, cases)

    optics = {"sony": "sony-cross", "portrait": "portrait-cross"}
    results, boards = {}, {}
    segmenter = Segmenter()
    try:
        for name, (original_role, answer_role) in targets.items():
            original = native[original_role]
            expected = finish_spatial(original, native[answer_role], STRENGTH)
            variants_by_arm = {}
            for arm, reports in records.items():
                identity = reports["identities"][cases[name].target.sha256]
                identity_path = path / arm / f"identity-{cases[name].target.sha256}.png"
                np.testing.assert_array_equal(read_export(identity_path, identity, original.shape), original)
                frames = reports["outputs"][name]
                variants_by_arm[arm] = {
                    role: read_export(path / arm / "cases" / name / f"{role}.png", record["output"], tuple(record["shape"]))
                    for role, record in frames.items()
                }
            variants_by_arm["half"] = {role: np.rint((native[original_role].astype(np.int16) + output) / 2).astype(np.uint8)
                                       for role, output in variants_by_arm["13"].items()}
            replay_report = {"accepted": False, "reason": "registration"}
            if layout["olympus"][1]:
                frame, replay_report = replay(native["olympus-own-off"], native["olympus-own-on"], original)
                if frame is not None:
                    replay_report["sha256"] = save(path / f"{name}-paired.png", frame)
                    variants_by_arm["paired"] = dict(off=original, on=frame)
            masks = {k: v for k, v in regions(segmenter, original).items() if k in ("whole", "face", "pale")}
            if not layout[optics[name]][1]:
                metrics = {}
            else:
                metrics = {arm: output_metrics(original, expected, images, masks)
                           for arm, images in variants_by_arm.items()}
            results[name] = dict(metrics=metrics, replay=replay_report, expected=save(path / f"{name}-expected.png", expected))
            boards[name] = {"target": original, "1.3": variants_by_arm["stable"]["on"], "13": variants_by_arm["13"]["on"],
                            "paired": variants_by_arm.get("paired", variants_by_arm["half"])["on"], "native expected": expected}
            if "paired" not in variants_by_arm:
                boards[name]["half"] = boards[name].pop("paired")
    finally:
        segmenter.close()
    panel(path / "compare.png", dict(sorted(boards.items())))
    panel(path / "author-toggle.png", {
        "Olympus": {role: native[f"olympus-own-{role}"] for role in ("off", "on")},
        "Sony": {"off": native["sony-own-off"], "author mask": native["sony-own-on"], "Olympus global": native["sony-cross-on"]},
    })
    return results, records


def run(base, source, cli, out, reverse):
    start = monotonic()
    if not all(path.is_absolute() and str(path).isascii() for path in (base, source, cli, out)):
        raise ValueError("Expected absolute ASCII paths")
    check(cli, CLI_SHAS["5.6.2"])
    torch.set_num_threads(4)
    out.mkdir(parents=True)
    native, receipts, metadata, layout = native_pass(base, out, cli, source, reverse)
    for k, (geometry, ok) in layout.items():
        print(f"{k}: alignment {ok} {geometry.get('gradient_cosine')}", flush=True)
    results, records = compare(out, native, receipts, layout, reverse)
    value = dict(native=receipts, media=metadata, geometry=layout, results=results, workbench=records,
                 checkpoint=CHECKPOINT, cli=CLI_SHAS["5.6.2"], strength=STRENGTH, home=HOME_SHA,
                 protocol=digest(PROTOCOL), code=digest(Path(__file__)))
    (out / "results.json").write_text(json.dumps(value, sort_keys=True, indent=2) + "\n", encoding="utf-8")
    if monotonic() - start >= 480:
        raise TimeoutError("Exceeded preregistered machine budget")


if __name__ == "__main__":
    parser = ArgumentParser(description=__doc__)
    parser.add_argument("base", type=Path)
    parser.add_argument("source", type=Path)
    parser.add_argument("cli", type=Path)
    parser.add_argument("out", type=Path)
    parser.add_argument("--reverse", action="store_true")
    args = parser.parse_args()
    run(args.base, args.source, args.cli, args.out, args.reverse)
