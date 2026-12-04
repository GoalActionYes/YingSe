"""Test matched Filmic baselines in a frozen two-scene darktable comparison."""
from argparse import ArgumentParser
from collections import Counter
from contextlib import closing
from hashlib import sha256
from pathlib import Path
import sqlite3
from struct import unpack_from

import numpy as np
import torch

from probe_darktable_embedded_history_replay import CLI_SHAS, pixels as native_pixels
from probe_gros_local_editor_channel import serving
from probe_leniwiec_film_stock import NAME, RAW_SHAS, STYLE_SHA, aligned, insert_style
from probe_leniwiec_paired_replay import BOUNDS, VIEWS, make_prediction
from probe_leniwiec_single_mapper import disable_default_sigmoid, export_native, score
from probe_portrait_published_edits import diagnose_alignment
from probe_rawmakase_warm_portraits import areas_for
from probe_target_mirror_chroma import checked_json, checked_rgb, digest, json_to, panel, save
from probe_warmth_development_workbench import CHECKPOINT, STRENGTH, Case, Picture, export_cases, read_export, research13
from spatial_render import finish_spatial


PARENT_SHA = "0d0a85fe9a9e35554381557a8af2c62e05cf7a4343af067a061eaa8de1144129"
PROTOCOL = Path(__file__).with_name("leniwiec-common-filmic-protocol.md")
PHASES = ("off", "on")


def keep_only_filmic(database):
    with closing(sqlite3.connect(database.as_uri() + "?mode=rw", uri=True)) as db, db:
        db.row_factory = sqlite3.Row
        query = "SELECT * FROM style_items ORDER BY styleid, num"
        style, = db.execute("SELECT id FROM styles WHERE name=?", (NAME,)).fetchall()
        before = [dict(row) for row in db.execute(query)]
        authored = [row for row in before if row["styleid"] == style["id"] and row["enabled"] == 1]
        filmic, = [row for row in authored if row["operation"] == "filmicrgb"]
        tone, = [row for row in authored if row["operation"] == "toneequal"]
        if tone["module"] != 2 or len(tone["op_params"]) != 72:
            raise ValueError("Unexpected tone equalizer format")
        details, = unpack_from("<i", tone["op_params"], offset=60)
        if details != 0:
            raise ValueError("The registered author style already disables luminance mask smoothing")
        # Omit these entries from the private import. A disabled entry can still override a default module.
        db.execute("DELETE FROM style_items WHERE styleid=? AND operation != 'filmicrgb'", (style["id"],))
        after = [dict(row) for row in db.execute(query)]
        expected = [row for row in before if row["styleid"] != style["id"] or row == filmic]
        if after != expected:
            raise ValueError("The private import changed an existing style or the retained Filmic payload")
    return {"filmic_payload_sha256": sha256(filmic["op_params"]).hexdigest(), "tone_equalizer_details": details}


def prepare(base, cli, root, style, name, native):
    source = base / "leniwiec-single-mapper-20261205-a" / "native" / name
    old = {phase: checked_rgb(source / f"{phase}-app.png", native["app_png"][phase]) for phase in PHASES}
    raw, = (base / "leniwiec-film-stock-20261205-a" / "native").glob(f"{name}.*")
    if digest(raw) != RAW_SHAS[name]:
        raise ValueError(f"Archived RAW changed: {name}")
    folder = root / name
    for directory in ("config", "cache", "temp"):
        (folder / directory).mkdir(parents=True)
    off_path, off_counts = export_native(cli, raw, folder, "off")
    expected = Counter(native["operation_counts"]["off"])
    if off_counts != expected:
        raise ValueError(f"Old baseline operations changed: {name}")
    np.testing.assert_array_equal(native_pixels(off_path), old["off"])
    disable_default_sigmoid(folder / "library.db")
    data = folder / "config" / "data.db"
    insert_style(data, style)
    identity = keep_only_filmic(data)
    path, counts = export_native(cli, raw, folder, "on")
    if expected.pop("sigmoid") != 1:
        raise ValueError("Old baseline does not have exactly one default Sigmoid")
    expected.update({"filmicrgb": 1})
    if counts != expected:
        raise ValueError(f"Unexpected Filmic-only baseline operations: {name}: {counts}")
    common = native_pixels(path)
    geometry = {phase: diagnose_alignment(frame, common) for phase, frame in old.items()}
    if not all(aligned(record) for record in geometry.values()):
        json_to(folder / "alignment-rejection.json", geometry)
        raise ValueError(f"New baseline cannot be scored at the frozen coordinates: {name}")
    new_path = folder / "filmic-base-app.png"
    picture = Picture(new_path, save(new_path, common))
    on_picture = Picture(source / "on-app.png", native["app_png"]["on"])
    return old, {"off": common, "on": old["on"]}, {"off": picture, "on": on_picture}, {
        **identity, "geometry": geometry, "base_sha256": picture.sha256, "styled_sha256": on_picture.sha256,
        "old_base_exact": True, "new_pipe_operations": dict(counts),
    }


def run(base, cli, out, reverse):
    if not all(path.is_absolute() and str(path).isascii() for path in (base, cli, out)):
        raise ValueError("Use absolute ASCII paths for the native CLI")
    parent = checked_json(base / "leniwiec-single-mapper-20261205-a" / "results.json", PARENT_SHA)
    style = base / "leniwiec-film-stock-intake-20261205" / "creator-style.dtstyle"
    if digest(cli) != CLI_SHAS["5.6.2"] or digest(style) != STYLE_SHA:
        raise ValueError("Native tool or authored style changed")
    if parent["checkpoint"] != CHECKPOINT or parent["strength"] != STRENGTH:
        raise ValueError("Frozen model or strength changed")

    torch.set_num_threads(4)
    order = sorted(BOUNDS, reverse=reverse)
    out.mkdir()
    controls, common, pictures, native = {}, {}, {}, {}
    for name in order:
        controls[name], common[name], pictures[name], native[name] = prepare(base, cli, out / "native", style,
                                                                              name, parent["native"][name])
    if len({row["filmic_payload_sha256"] for row in native.values()}) != 1:
        raise ValueError("The two Filmic baselines do not share the same curve")

    cases = {name: Case(pictures[name]["off"], pictures[other], {})
             for name, other in zip(order, order[::-1], strict=True)}
    folder = out / "13"
    with serving(research13(folder)) as server:
        receipt = export_cases(server, folder, cases)
    paired_dir = out / "paired"
    paired_dir.mkdir()
    predictions = {name: make_prediction(common[other], common[name]["off"], paired_dir, name)
                   for name, other in zip(order, order[::-1], strict=True)}
    json_to(out / "predictions.json", {name: {"paired": predictions[name], "13": receipt["outputs"][name]}
                                     for name in sorted(order)})

    results, views = {}, {}
    for name in order:
        original = common[name]["off"]
        truth = finish_spatial(original, common[name]["on"], STRENGTH)
        areas = areas_for(controls[name]["off"], BOUNDS[name])
        masks = {zone: areas[zone] for zone in VIEWS}
        sha = pictures[name]["off"].sha256
        identity = read_export(folder / f"identity-{sha}.png", receipt["identities"][sha], original.shape)
        np.testing.assert_array_equal(identity, original)
        normal = {phase: read_export(folder / "cases" / name / f"{phase}.png",
                                     receipt["outputs"][name][phase]["output"], original.shape) for phase in PHASES}
        paired = {phase: checked_rgb(paired_dir / row["file"], row["sha256"])
                  for phase, row in predictions[name].items()}
        scores = {"13": score(original, truth, normal, masks, True),
                  "paired": score(original, truth, paired, masks,
                                  all(row["fit"]["accepted"] for row in predictions[name].values()))}
        results[name] = {"matched_filmic": scores, "previous": parent["cases"][name]["new"],
                         "identity_exact": True, "paired_fit": {phase: row["fit"] for phase, row in predictions[name].items()},
                         "outputs": {"13": {phase: receipt["outputs"][name][phase]["output"] for phase in PHASES},
                                     "paired": {phase: row["sha256"] for phase, row in predictions[name].items()}}}
        views[name] = {"old baseline": controls[name]["off"], "Filmic baseline": original, "13": normal["on"],
                       "paired": paired["on"], "native look": truth}
        print(name, {mode: row["passed"] for mode, row in scores.items()}, flush=True)
    json_to(out / "results.json", {"parent_sha256": PARENT_SHA, "protocol_sha256": digest(PROTOCOL),
                                   "script_sha256": digest(Path(__file__)), "style_sha256": STYLE_SHA,
                                   "renderer_sha256": digest(cli), "checkpoint": CHECKPOINT, "strength": STRENGTH,
                                   "native": native, "bounds": BOUNDS, "cases": dict(sorted(results.items())),
                                   "comparison_sha256": panel(out / "compare.png", dict(sorted(views.items())))})


if __name__ == "__main__":
    parser = ArgumentParser(description=__doc__)
    for name in ("base", "cli", "out"):
        parser.add_argument(name, type=Path)
    parser.add_argument("--reverse", action="store_true")
    run(**vars(parser.parse_args()))
