"""Remove only the default Sigmoid from a frozen styled darktable reference."""

from argparse import ArgumentParser
from collections import Counter
from contextlib import closing
from pathlib import Path
import re
import sqlite3
import subprocess
from time import monotonic

import numpy as np
from PIL import Image
import torch

from probe_darktable_embedded_history_replay import CLI_SHAS, pixels as native_pixels
from probe_gros_local_editor_channel import serving
from probe_leniwiec_film_stock import NAME, RAW_SHAS, STYLE_SHA, aligned, insert_style
from probe_leniwiec_paired_replay import BOUNDS, PARENT_SHA, VIEWS, gate, make_prediction
from probe_lutbench_shared_look_coverage import measure
from probe_portrait_published_edits import diagnose_alignment
from probe_rawmakase_warm_portraits import areas_for
from probe_target_mirror_chroma import checked_json, checked_rgb, digest, json_to, panel, save
from probe_warmth_development_workbench import CHECKPOINT, STRENGTH, Case, Picture, export_cases, read_export, research13
from spatial_render import finish_spatial


PROTOCOL = Path(__file__).with_name("leniwiec-single-mapper-protocol.md")
PAIRED_SHA = "7d1af1f2b9bfa332fbceb78989f07fc3d1417c13a4b63cc702fd8dce5542222d"


def export_native(cli, raw, workspace, phase):
    args = [cli.as_posix(), raw.as_posix(), (workspace / f"{phase}.png").as_posix(), "--width", "1024",
            "--height", "1024", "--icc-type", "srgb", "--library", (workspace / "library.db").as_posix()]
    if phase == "on":
        args += ["--style", NAME]
    args += ["--core", "--configdir", (workspace / "config").as_posix(),
             "--cachedir", (workspace / "cache").as_posix(), "--tmpdir", (workspace / "temp").as_posix(),
             "--disable-opencl", "-t", "2", "-d", "pipe", "--conf", "write_sidecar_files=never",
             "--conf", "plugins/imageio/format/png/bpp=8"]
    log = workspace / f"{phase}.log"
    with log.open("wb") as stream:
        subprocess.run(args, cwd=cli.parent, stdout=stream, stderr=subprocess.STDOUT, timeout=85,
                       check=True, creationflags=subprocess.CREATE_NO_WINDOW)
    path = workspace / f"{phase}.png"
    with Image.open(path) as image:
        if image.mode != "RGB" or not image.info.get("icc_profile"):
            raise ValueError("Native render must be profiled RGB8")
    counts = Counter(re.findall(r"process\s+CPU \[export\]\s+(\w+)(?:\.\d+)?\s+",
                                log.read_text(encoding="utf-8", errors="replace")))
    return path, counts


def disable_default_sigmoid(library):
    query = "SELECT * FROM history ORDER BY imgid, num"
    with closing(sqlite3.connect(library.as_uri() + "?mode=rw", uri=True)) as db, db:
        db.row_factory = sqlite3.Row
        before = [dict(row) for row in db.execute(query)]
        changes = [row for row in before if row["operation"] == "sigmoid" and row["enabled"] == 1]
        change, = changes
        change["enabled"] = 0
        db.execute("UPDATE history SET enabled=0 WHERE imgid=? AND num=?", (change["imgid"], change["num"]))
        if [dict(row) for row in db.execute(query)] != before:
            raise ValueError("Changed unrelated history")
        return change["num"]


def prepare(base, previous, cli, output, archive, order):
    style = base / "leniwiec-film-stock-intake-20261205" / "creator-style.dtstyle"
    if digest(style) != STYLE_SHA or digest(cli) != CLI_SHAS["5.6.2"]:
        raise ValueError("Unexpected authored style or renderer identity")
    photos, paths, records = {}, {}, {}
    for name in order:
        folder = output / name
        for sub in ("config", "cache", "temp"):
            (folder / sub).mkdir(parents=True)
        raw, = (previous / "native").glob(f"{name}.*")
        if digest(raw) != RAW_SHAS[name]:
            raise ValueError(f"Unexpected RAW identity: {name}")
        archived = archive["native"][name]
        expected = {phase: checked_rgb(previous / "native" / f"{name}-{phase}-app.png", archived[phase]["app_sha256"])
                    for phase in ("off", "on")}
        off_path, off_counts = export_native(cli, raw, folder, "off")
        if off_counts != Counter(archived["off"]["operations"]):
            raise ValueError(f"Original pipeline changed: {name}")
        off = native_pixels(off_path)
        np.testing.assert_array_equal(off, expected["off"])
        item = disable_default_sigmoid(folder / "library.db")
        insert_style(folder / "config" / "data.db", style)
        on_path, on_counts = export_native(cli, raw, folder, "on")
        expected_counts = Counter(archived["on"]["operations"])
        if expected_counts.pop("sigmoid") != 1 or on_counts != expected_counts:
            raise ValueError(f"Styled pipeline differs beyond Sigmoid: {name}: {on_counts}")
        on = native_pixels(on_path)
        geometry = {role: diagnose_alignment(image, on) for role, image in expected.items()}
        if not all(aligned(record) for record in geometry.values()):
            json_to(folder / "alignment-rejection.json", geometry)
            raise ValueError(f"Target cannot be scored in frozen coordinates: {name}: {geometry}")
        photos[name] = {"off": off, "on": on}
        paths[name] = {}
        for phase, photo in photos[name].items():
            path = folder / f"{phase}-app.png"
            paths[name][phase] = Picture(path, save(path, photo))
        records[name] = {"raw": RAW_SHAS[name], "alignment": geometry, "only_disabled_history_row": item,
                         "native_png": {"off": digest(off_path), "on": digest(on_path)},
                         "app_png": {phase: pic.sha256 for phase, pic in paths[name].items()},
                         "operation_counts": {"off": dict(off_counts), "on": dict(on_counts)}}
        print(name, "default Sigmoid only removed; native coordinates verified", flush=True)
    return photos, paths, records


def score(original, truth, frames, masks, admitted):
    off, on = frames["off"], frames["on"]
    values = {
        "off": {area: measure(off, original, original, mask) for area, mask in masks.items()},
        "on": {area: measure(on, original, truth, mask) for area, mask in masks.items()},
        "difference": {area: measure(on, original, truth, mask, before=off) for area, mask in masks.items()},
    }
    return {"metrics": values, "passed": gate(values, admitted)}


def assess(folder, previous, name, other, paths, photos, archive, old, receipt):
    original = photos[name]["off"]
    expected = finish_spatial(original, photos[name]["on"], STRENGTH)
    areas = areas_for(original, BOUNDS[name])
    masks = {zone: areas[zone] for zone in VIEWS}
    sha = paths[name]["off"].sha256
    np.testing.assert_array_equal(read_export(folder / f"identity-{sha}.png", receipt["identities"][sha], original.shape), original)
    normal = {phase: read_export(folder / "cases" / name / f"{phase}.png", row["output"], original.shape)
              for phase, row in receipt["outputs"][name].items()}
    prior = archive["scores"][name]["metrics"]["13"]["png"]
    old_off = read_export(previous / "13" / "cases" / name / "off.png", prior["off"], original.shape)
    np.testing.assert_array_equal(old_off, normal["off"])
    replay = make_prediction(photos[other], original, folder, name)
    paired = {phase: checked_rgb(folder / record["file"], record["sha256"]) for phase, record in replay.items()}
    old_truth = finish_spatial(original, checked_rgb(previous / "native" / f"{name}-on-app.png",
                                                   archive["native"][name]["on"]["app_sha256"]), STRENGTH)
    new = {"13": score(original, expected, normal, masks, True),
           "paired": score(original, expected, paired, masks, all(row["fit"]["accepted"] for row in replay.values()))}
    comparison = {"original": original, "13 current": normal["on"], "paired current": paired["on"],
                  "two tone maps": old_truth, "one tone map": expected}
    data = {"new": new, "old": {mode: old["cases"][name]["methods"][mode] for mode in new},
            "paired_predictions": replay, "normal_png": {phase: row["output"] for phase, row in receipt["outputs"][name].items()},
            "same_image": True, "unchanged_reference_identical": True}
    return data, comparison


def run(base, cli, out, reverse):
    start = monotonic()
    if not all(path.is_absolute() and str(path).isascii() for path in (base, cli, out)):
        raise ValueError("Use absolute ASCII CLI paths")
    previous = base / "leniwiec-film-stock-20261205-a"
    old_pair = base / "leniwiec-paired-replay-20261205-final-a" / "results.json"
    archive = checked_json(previous / "results.json", PARENT_SHA)
    old = checked_json(old_pair, PAIRED_SHA)
    if archive["candidate_checkpoint"] != CHECKPOINT or old["strength"] != STRENGTH:
        raise ValueError("Frozen model or export strength changed")
    order = tuple(sorted(RAW_SHAS, reverse=reverse))
    torch.set_num_threads(4)
    out.mkdir()
    photos, paths, records = prepare(base, previous, cli, out / "native", archive, order)
    json_to(out / "native.json", records)
    cases = {name: Case(paths[name]["off"], paths[other], {}) for name, other in zip(order, order[::-1], strict=True)}
    folder = out / "13"
    with serving(research13(folder)) as server:
        receipt = export_cases(server, folder, cases)
    results, boards = {}, {}
    for name, other in zip(order, order[::-1], strict=True):
        results[name], boards[name] = assess(folder, previous, name, other, paths, photos, archive, old, receipt)
        print(name, {mode: record["passed"] for mode, record in results[name]["new"].items()}, flush=True)
    json_to(out / "results.json", {"parent_sha256": PARENT_SHA, "paired_sha256": PAIRED_SHA,
                                  "protocol_sha256": digest(PROTOCOL), "code_sha256": digest(Path(__file__)),
                                  "style_sha256": STYLE_SHA, "render_cli_sha256": digest(cli),
                                  "checkpoint": CHECKPOINT, "strength": STRENGTH, "bounds": BOUNDS, "native": records,
                                  "cases": dict(sorted(results.items())),
                                  "comparison_sha256": panel(out / "compare.png", dict(sorted(boards.items())))})
    print(f"Completed after {monotonic() - start:.2f} seconds", flush=True)


if __name__ == "__main__":
    parser = ArgumentParser(description=__doc__)
    parser.add_argument("base", type=Path)
    parser.add_argument("cli", type=Path)
    parser.add_argument("out", type=Path)
    parser.add_argument("--reverse", action="store_true")
    run(**vars(parser.parse_args()))
