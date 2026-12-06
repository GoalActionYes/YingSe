"""Compare ordinary cross-scene PNG exports under real lighting and a known grade."""

from argparse import ArgumentParser
from itertools import product
from pathlib import Path

import numpy as np
import torch

from probe_arri_shared_look import metrics
from probe_global_warm_light_look_overlap import cohorts, mae
from probe_gros_local_editor_channel import serving
from probe_openstill_look_intake import apply_table, read_tables
from probe_target_mirror_chroma import checked_json, checked_rgb, digest, json_to, panel, save
from probe_warmth_development_workbench import (
    CHECKPOINT, STABLE_SHA, STRENGTH, Case, Picture, export_cases, read_export, record_routes, research13, stable,
)
from spatial_render import finish_spatial


CAPTURE = "9bda3b2a535dba5df741b30da4072d8afb94f150d712f898f2fe39b722bf1fc2"
LIGHTS = ("3200", "4400")
REPEATS = ("r1", "r2")
STATES = ("off", "on")
FRAMES = dict(zip(product(LIGHTS, REPEATS), ("0001_DSC_9315", "0001_DSC_9390", "0004_DSC_9782", "0004_DSC_9857"),
                  strict=True))
LOOK = "golden-hour"
FAMILIES = ("mit", "gros")
PROTOCOL = Path(__file__).with_name("sidd-s6-cross-scene-protocol.md")


def key(*parts):
    return "-".join(parts)


def references(source, out, table):
    receipt = checked_json(source / "results.json", CAPTURE)
    pixels, pictures = {}, {}
    for (light, repeat), stem in FRAMES.items():
        original = checked_rgb(source / f"{stem}.png", receipt["frames"][f"{stem}.DNG"]["png_sha256"])
        for state, rgb in zip(STATES, (original, apply_table(original, table)), strict=True):
            label = key(light, repeat, state)
            pixels[label] = rgb
            path = out / f"{label}.png"
            pictures[label] = Picture(path, save(path, rgb))
    return pixels, pictures


def score(original, expected, frames, mask):
    pairs = {}
    for light, repeat in FRAMES:
        off, on = (frames[key(light, repeat, state)] for state in STATES)
        row = metrics(original, expected, off, on, mask)
        requires_projection = row["original_matches_authored_mae"] > 1
        row["passed"] = (max(row["off_matches_original_mae"], row["on_matches_authored_mae"], row["response_mae"]) <= 3
                         and (not requires_projection or (row["projection"] is not None
                                                          and .75 <= row["projection"] <= 1.25)))
        pairs[key(light, repeat)] = row
    same = {key(light, state): mae(frames[key(light, "r1", state)][mask], frames[key(light, "r2", state)][mask])
            for light, state in product(LIGHTS, STATES)}
    changed = {key(left, right, state): mae(frames[key("3200", left, state)][mask], frames[key("4400", right, state)][mask])
               for left, right, state in product(REPEATS, REPEATS, STATES)}
    return {"pixels": int(mask.sum()), "same_light_drift": same, "changed_light_drift": changed, "pairs": pairs,
            "passed": max(*same.values(), *changed.values()) <= 3 and all(row["passed"] for row in pairs.values())}


def evaluate(out, family, fixture, references, receipts, case, table):
    _, _, original, areas, _ = fixture
    expected = finish_spatial(original, apply_table(original, table), STRENGTH)
    frames = {}
    for method, receipt in receipts.items():
        root = out / method
        original_hash = case.target.sha256
        still = read_export(root / f"identity-{original_hash}.png", receipt["identities"][original_hash], original.shape)
        np.testing.assert_array_equal(still, original)
        frames[method] = {role: read_export(root / "cases" / family / f"{role}.png", row["output"], original.shape)
                          for role, row in sorted(receipt["outputs"][family].items())}
    frames["half"] = {role: finish_spatial(original, rgb, .5) for role, rgb in frames["13"].items()}
    analysis = out / "analysis" / family
    analysis.mkdir(parents=True)
    files = {f"half-{role}": save(analysis / f"half-{role}.png", rgb) for role, rgb in frames["half"].items()}
    files["expected"] = save(analysis / "expected.png", expected)
    files["board"] = panel(analysis / "compare.png", {
        role: {"reference": ref, **{name: images[role] for name, images in frames.items()},
               "expected": expected if role.endswith("-on") else original}
        for role, ref in sorted(references.items())
    })
    scores = {method: {name: score(original, expected, images, mask) for name, mask in areas.items()}
              for method, images in frames.items()}
    complete = {name: all(row["passed"] for row in regions.values()) for name, regions in scores.items()}
    return {"scores": scores, "files": files, "complete": complete}


def run(base, out, reverse):
    if STRENGTH != .8:
        raise ValueError("Expected the existing 80 percent export strength")
    torch.set_num_threads(4)
    out.mkdir()
    tables, identities, _ = read_tables(base / "openstill-look-intake-source")
    table = tables[LOOK]
    inputs = out / "inputs"
    inputs.mkdir()
    pixels, refs = references(base / "sidd-s6-fixed-warmth-a", inputs, table)
    fixtures = cohorts(base)
    cases = {}
    for family in sorted(FAMILIES, reverse=reverse):
        original = fixtures[family][2]
        path = inputs / f"{family}.png"
        cases[family] = Case(Picture(path, save(path, original)), dict(sorted(refs.items(), reverse=reverse)), {})
    receipts = {}
    for name, factory in (("stable", stable), ("13", research13)):
        folder = out / name
        folder.mkdir()
        with serving(factory(folder / "session")) as server:
            receipt = export_cases(server, folder, cases)
            if name == "13":
                record_routes(folder / "session", receipt)
                if any(row["analysis"]["method"] != "grid" for roles in receipt["outputs"].values()
                       for row in roles.values()):
                    raise ValueError("Expected the ordinary spatial route for these cross-scene references")
        receipts[name] = receipt
    json_to(out / "exports.json", receipts)
    results = {family: evaluate(out, family, fixtures[family], pixels, receipts, cases[family], table)
               for family in sorted(cases)}
    json_to(out / "results.json", {"protocol": digest(PROTOCOL), "capture": CAPTURE, "look": identities[LOOK],
                                   "stable_algorithm": STABLE_SHA, "checkpoint": CHECKPOINT, "strength": STRENGTH,
                                   "exports": digest(out / "exports.json"), "results": results})
    print({family: row["complete"] for family, row in results.items()}, flush=True)


if __name__ == "__main__":
    parser = ArgumentParser(description=__doc__)
    parser.add_argument("base", type=Path)
    parser.add_argument("out", type=Path)
    parser.add_argument("--reverse", action="store_true")
    run(**vars(parser.parse_args()))
