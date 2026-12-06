"""Render a frozen authored style with darktable and measure ordinary YingSe PNG exports."""

from argparse import ArgumentParser
from collections import Counter
from contextlib import closing
import json
from pathlib import Path
import re
import shutil
import sqlite3
import subprocess
from time import monotonic
from xml.etree import ElementTree

import numpy as np
from PIL import Image
import torch

from audit_playraw_sky_xmp import payload
from probe_darktable_embedded_history_replay import CLI_SHAS, pixels as native_pixels
from probe_lutbench_shared_look_coverage import measure
from probe_portrait_published_edits import diagnose_alignment
from probe_rawmakase_warm_portraits import areas_for, imported_exports
from probe_target_mirror_chroma import digest, json_to, panel, save
from probe_warmth_development_workbench import CHECKPOINT, STABLE_SHA, STRENGTH, Case, Picture, read_export
from spatial_render import finish_spatial


ROOT = Path(__file__).parent
PROTOCOL = ROOT / "leniwiec-film-stock-protocol.md"
REGIONS = ROOT / "signature-portrait-opposed-grades-regions.json"
NAME = "Leniwiec Film Stock"
STYLE_SHA = "c360f01a0c9b6d73af97e36a640e4ccf676a2a50a9b64d86174f8c8b8583b028"
REGION_SHA = "48a9d9b5c186dcfce71160615d53eca959a8a815e9cfe643638043b4092de340"
RAW_SHAS = {
    "arcade": "0201e5a2ce31e3d61af5db8fbaf97cc2e09a83e26942e4cf2c907cbf907c03db",
    "brick": "1fc414dcd42ef44d298db14c580c633a606c7e3e0cb4a80bc46c2ba776d15960",
}
OPERATIONS = Counter(toneequal=1, grain=1, filmicrgb=1, colorbalancergb=4, channelmixerrgb=1)
ZONES = ("whole", "skin", "light_material")


def insert_style(database, source, *, name=NAME, operations=OPERATIONS):
    """Stage unchanged module payloads using the 5.6.2 style schema in a private CLI database."""
    style = ElementTree.parse(source).getroot()
    if style.findtext("info/name") != name:
        raise ValueError("Unexpected style name")
    plugins = style.findall("style/plugin")
    if Counter(row.findtext("operation") for row in plugins) != operations:
        raise ValueError("Style modules differ from the registered source")
    with closing(sqlite3.connect(database.as_uri() + "?mode=rw", uri=True)) as db, db:
        if db.execute("SELECT 1 FROM styles WHERE name=?", (name,)).fetchone():
            raise ValueError("The style is already loaded in this private database")
        style_id = db.execute("INSERT INTO styles (name, description, iop_list) VALUES (?, ?, ?)",
                              (name, style.findtext("info/description"), style.findtext("info/iop_list", ""))).lastrowid
        db.executemany(
            "INSERT INTO style_items (styleid, num, module, operation, op_params, enabled, blendop_params, "
            "blendop_version, multi_priority, multi_name, multi_name_hand_edited) VALUES (?,?,?,?,?,?,?,?,?,?,?)",
            [(style_id, int(row.findtext("num")), int(row.findtext("module")), row.findtext("operation"),
              payload(row.findtext("op_params")), int(row.findtext("enabled")), payload(row.findtext("blendop_params")),
              int(row.findtext("blendop_version")), int(row.findtext("multi_priority")), row.findtext("multi_name"),
              int(row.findtext("multi_name_hand_edited", "0"))) for row in plugins],
        )


def render(cli, raw, folder, label, styled=False, *, name=NAME, required_operations=OPERATIONS):
    destination = folder / f"{label}.png"
    log = folder / f"{label}.log"
    args = [cli.as_posix(), raw.as_posix(), destination.as_posix(), "--width", "1024", "--height", "1024",
            "--icc-type", "srgb"]
    if styled:
        args += ["--style", name]
    args += ["--core", "--configdir", (folder / "config").as_posix(),
             "--cachedir", (folder / "cache").as_posix(), "--tmpdir", (folder / "temp").as_posix(),
             "--disable-opencl", "-t", "2", "-d", "pipe", "--conf", "write_sidecar_files=never",
             "--conf", "plugins/imageio/format/png/bpp=8"]
    with log.open("wb") as stream:
        subprocess.run(args, cwd=cli.parent, stdout=stream, stderr=subprocess.STDOUT,
                       check=True, timeout=100, creationflags=subprocess.CREATE_NO_WINDOW)
    with Image.open(destination) as image:
        if image.mode != "RGB" or max(image.size) != 1024 or not image.info.get("icc_profile"):
            raise ValueError(f"Expected profiled 1024-pixel RGB8 render: {destination}")
        size = list(image.size)
    processing = log.read_text(encoding="utf-8", errors="replace")
    operations = Counter(re.findall(r"process\s+CPU \[export\]\s+(\w+)(?:\.\d+)?\s+", processing))
    if not operations or (styled and required_operations - operations):
        raise ValueError(f"Could not confirm every authored module rendered: {log}")
    return {"sha256": digest(destination), "size": size, "operations": dict(operations)}


def prepare(base, cli, folder, order):
    src = base / "signature-portrait-opposed-grades-source-a"
    old = base / "signature-portrait-opposed-grades-prepared-a"
    style = base / "leniwiec-film-stock-intake-20261205" / "creator-style.dtstyle"
    for path, expected in ((cli, CLI_SHAS["5.6.2"]), (style, STYLE_SHA), (REGIONS, REGION_SHA)):
        if digest(path) != expected:
            raise ValueError(f"Frozen input changed: {path}")
    originals = {row["key"]: row for row in json.loads((src / "sources.json").read_bytes())}
    registered = json.loads((old / "sources.json").read_bytes())
    folder.mkdir()
    for name in ("config", "cache", "temp"):
        (folder / name).mkdir()
    records = {}
    pictures = {}
    raw_inputs = {}
    for name in order:
        raw = src / originals[name]["file"]
        if digest(raw) != RAW_SHAS[name]:
            raise ValueError(f"Source fingerprint mismatch: {raw}")
        local = folder / (name + raw.suffix)
        shutil.copyfile(raw, local)
        raw_inputs[name] = local
        records[name] = {"raw": RAW_SHAS[name], "off": render(cli, local, folder, f"{name}-off")}
    insert_style(folder / "config" / "data.db", style)
    for name in order:
        raw = raw_inputs[name]
        entry = records[name]
        entry["on"] = render(cli, raw, folder, f"{name}-on", styled=True)
        off, on = (native_pixels(folder / f"{name}-{phase}.png") for phase in ("off", "on"))
        alignment = diagnose_alignment(off, on)
        entry["off_on_alignment"] = alignment
        if not aligned(alignment) or np.array_equal(off, on):
            json_to(folder / "partial-evidence.json", records)
            raise ValueError(f"Cannot admit the native style comparison for {name}")
        old_off = old / f"{name}-off.png"
        previous = registered["images"][name]["images"]["off"]
        if digest(old_off) != previous["sha256"]:
            raise ValueError(f"Registered region image changed: {old_off}")
        old_pixels = native_pixels(old_off)
        size = old_pixels.shape[1::-1]
        normalized = {phase: native_pixels(folder / f"{name}-{phase}.png", size) for phase in ("off", "on")}
        geometry = diagnose_alignment(old_pixels, normalized["off"])
        entry["old_to_native_geometry"] = geometry
        entry["registered_regions_admitted"] = aligned(geometry)
        if not entry["registered_regions_admitted"]:
            normalized = {"off": off, "on": on}
        pictures[name] = {}
        for phase, image in normalized.items():
            path = folder / f"{name}-{phase}-app.png"
            pictures[name][phase] = Picture(path, save(path, image))
            entry[phase]["app_sha256"] = pictures[name][phase].sha256
        print(f"{name}: render alignment {alignment}, prior geometry {geometry}", flush=True)
    return records, pictures


def aligned(metrics):
    return metrics["same_coordinates"] and max(map(abs, metrics["shift"])) <= 1


def accepted(parts):
    return all(row["available"] and row["mae"] <= 3 and (
        .75 <= row["projection"] <= 1.25 if row["projection"] is not None else False
    ) for row in parts.values())


def compare(folder, name, case, pictures, records, receipts, declared_regions):
    original = native_pixels(case.target.path)
    expected = finish_spatial(original, native_pixels(pictures[name]["on"].path), STRENGTH)
    bounds = declared_regions[name] if records[name]["registered_regions_admitted"] else {}
    zones = {key: area for key, area in areas_for(original, bounds).items() if key in ZONES}
    original_hash = case.target.sha256
    output = {"metrics": {}, "same_image": {}, "declared_regions": dict.fromkeys(ZONES, False)}
    output["declared_regions"].update({name: True for name in zones})
    frames = {}
    for phase, reference in case.references.items():
        frames[phase] = {}
        for version, receipt in receipts.items():
            identity = read_export(folder / version / f"identity-{original_hash}.png",
                                   receipt["identities"][original_hash], original.shape)
            np.testing.assert_array_equal(identity, original)
            output["same_image"][version] = True
            proof = receipt["outputs"][name][phase]["output"]
            exported = folder / version / "cases" / name / f"{phase}.png"
            frames[phase][version] = read_export(exported, proof, original.shape)
            output["metrics"].setdefault(version, {"png": {}})["png"][phase] = digest(exported)
        half = finish_spatial(original, frames[phase]["13"], .5)
        frames[phase]["half"] = half
        output["metrics"].setdefault("half", {"png": {}})["png"][phase] = save(folder / f"{name}-half-{phase}.png", half)
    for version, score in output["metrics"].items():
        off, on = (frames[phase][version] for phase in ("off", "on"))
        score["off"] = {zone: measure(off, original, original, mask) for zone, mask in zones.items()}
        score["on"] = {zone: measure(on, original, expected, mask) for zone, mask in zones.items()}
        score["difference"] = {zone: measure(on, original, expected, mask, off) for zone, mask in zones.items()}
        score["complete_pass"] = (set(zones) == set(ZONES) and accepted(score["on"]) and
                                  accepted(score["difference"]) and
                                  all(row["available"] and row["mae"] <= 3 for row in score["off"].values()))
    board = {phase: {"target": original, "ref": native_pixels(case.references[phase].path),
                     "1.3": frames[phase]["stable"], "13": frames[phase]["13"],
                     "known": expected if phase == "on" else original} for phase in ("off", "on")}
    return output, board


def run(base, cli, output, reverse):
    if not all(path.is_absolute() and str(path).isascii() for path in (base, cli, output)):
        raise ValueError("Use an existing ASCII drive mapping for darktable paths")
    order = tuple(sorted(RAW_SHAS, reverse=reverse))
    stroke = monotonic()
    torch.set_num_threads(4)
    output.mkdir()
    records, pictures = prepare(base, cli, output / "native", order)
    json_to(output / "native.json", records)
    cases = {name: Case(pictures[name]["off"], dict(pictures[other]), {})
             for name, other in (order, order[::-1])}
    receipts = imported_exports(output, cases)
    declared_regions = json.loads(REGIONS.read_bytes())
    scores, board = {}, {}
    for name, case in cases.items():
        scores[name], row = compare(output, name, case, pictures, records, receipts, declared_regions)
        board.update({f"{name}-{phase}": value for phase, value in row.items()})
    result = {"style_sha256": STYLE_SHA, "renderer_sha256": digest(cli), "region_sha256": REGION_SHA,
              "protocol_sha256": digest(PROTOCOL), "script_sha256": digest(Path(__file__)),
              "stable_algorithm": STABLE_SHA, "candidate_checkpoint": CHECKPOINT, "strength": STRENGTH,
              "native": records, "scores": scores, "board_sha256": panel(output / "compare.png", dict(sorted(board.items())))}
    json_to(output / "results.json", result)
    print({name: {version: row["complete_pass"] for version, row in score["metrics"].items()}
           for name, score in scores.items()}, flush=True)
    print(f"{monotonic() - stroke:.1f} s", flush=True)


if __name__ == "__main__":
    parser = ArgumentParser(description=__doc__)
    parser.add_argument("base", type=Path)
    parser.add_argument("cli", type=Path)
    parser.add_argument("output", type=Path)
    parser.add_argument("--reverse", action="store_true")
    run(**vars(parser.parse_args()))
