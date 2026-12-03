"""Replay the real-reference development suite through a normal image workbench."""
from argparse import ArgumentParser
from dataclasses import dataclass
from importlib import import_module
from json import loads
from pathlib import Path

import numpy as np
from PIL import Image
import torch

from probe_fuji_classic_chrome import DIRECTIONS, areas as fuji_areas
from probe_global_warm_light_look_overlap import ROLES, cohorts, mae
from probe_gros_local_editor_channel import serving
from probe_lutbench_shared_look_coverage import measure
from probe_openstill_look_intake import apply_table, read_tables
from probe_target_mirror_chroma import STRENGTH, checked_json, checked_rgb, digest, json_to, panel
from probe_warmth_development_workbench import Case, Picture, export_cases, read_export, research13
from spatial_render import finish_spatial


PROTOCOL = Path(__file__).with_name("real-reference-regression-protocol.md")
FUJI = "fuji-classic-chrome-v1"
SCREEN = "uw-screen-light-control-v1"
ROOM = "target-lamp-crossed-look-a"
ARCHIVES = {
    FUJI: "aba8e95c1d3beb9fd75e885376d955cdd223e3e86c4a0a6552c9c9be143730b5",
    SCREEN: "ec24145fbfdf30ab29c4d98aaca4c975507b56e02648233cd257ff9e50e83cfe",
    ROOM: "f068273d97f590e61d030611db798fd021f9722998199aa42e3cede4b73a36b4",
}
ROOM_INPUTS = "e050a7f9b95283f3149fe58060ca3fd49f0548d849d41ee434c0521657f587af"


@dataclass(frozen=True)
class Fixture:
    name: str
    case: Case
    historical: dict
    archive_output: Path
    finished_reference: Picture | None = None


def fixtures(base):
    receipts = {path: checked_json(base / path / "exports.json", checksum)
                for path, checksum in ARCHIVES.items()}
    fuji_root = base / FUJI
    fuji = receipts[FUJI]["13"]
    for target, reference in DIRECTIONS:
        rows = fuji["outputs"][target]
        target_photo = Picture(fuji_root / "inputs" / f"{target}-off.png", fuji["targets"][target])
        refs = {state: Picture(fuji_root / "inputs" / f"{reference}-{state}.png", row["reference"])
                for state, row in rows.items()}
        truth = Picture(fuji_root / "inputs" / f"{target}-on.png", fuji["outputs"][reference]["on"]["reference"])
        yield Fixture(f"fuji-{target}", Case(target_photo, refs, {}), rows,
                      fuji_root / "13" / "cases" / target, truth)

    screen_root = base / SCREEN
    screen = receipts[SCREEN]["13"]
    for key in ("zoom_video1", "zoom_video2"):
        rows = screen["outputs"][key]
        target_photo = Picture(screen_root / "target.png", screen["targets"][key])
        refs = {role: Picture(screen_root / key / f"{role}.png", rows[role]["reference"]) for role in ROLES}
        yield Fixture(f"screen-{key}", Case(target_photo, refs, {}), rows, screen_root / "13" / "cases" / key)

    room_root = base / ROOM
    room = receipts[ROOM]
    inputs = room_root / "input" / "mit"
    for lamp in ("target-base", "target-relit"):
        path = f"mit/{lamp}"
        rows = room["outputs"][path]
        target_photo = Picture(inputs / f"{lamp}.png", room["targets"][path])
        refs = {role: Picture(inputs / f"ref-{role}.png", rows[role]["reference"]) for role in ROLES}
        yield Fixture(f"mit-{lamp}", Case(target_photo, refs, {}), rows, room_root / "normal" / "cases" / path)


def room_masks(base):
    root = base / ROOM
    registered = checked_json(root / "inputs.json", ROOM_INPUTS)["mit"]["regions"]
    result = {}
    for region, identity in registered.items():
        path = root / "input" / "mit" / f"region-{region}.png"
        if digest(path) != identity:
            raise ValueError(f"Changed MIT measurement area {region}")
        with Image.open(path) as image:
            result[region] = np.asarray(image.convert("L")) > 0
    return result


def passes(row):
    if not row["available"] or row["mae"] > 3:
        return False
    return row["projection"] is None or .75 <= row["projection"] <= 1.25


def scores(original, desired, frames, areas):
    suffixes = ("",) if "off" in frames else ("base-", "captured-")
    regions = {}
    for name, area in areas.items():
        edits = {}
        for prefix in suffixes:
            off, on = frames[prefix + "off"], frames[prefix + "on"]
            edits[prefix.rstrip("-") or "reference"] = {
                "off": measure(off, original, original, area),
                "on": measure(on, original, desired, area),
                "increment": measure(on, original, desired, area, before=off),
            }
        drift = {state: mae(frames[f"base-{state}"][area], frames[f"captured-{state}"][area])
                 for state in ("off", "on")} if len(suffixes) == 2 else {}
        regions[name] = {"edits": edits, "reference_light_drift": drift,
                         "passed": all(passes(value) for row in edits.values() for value in row.values())
                                   and all(value <= 3 for value in drift.values())}
    return regions


def changes(baseline, candidate):
    comparisons = {}
    for zone, old in baseline.items():
        current = candidate[zone]
        comparisons[zone] = {}
        for lamp, edits in old["edits"].items():
            for state, previous in edits.items():
                row = current["edits"][lamp][state]
                comparisons[zone][f"{lamp}/{state}"] = {
                    "mae_delta": row["mae"] - previous["mae"] if row["available"] and previous["available"] else None,
                    "lost_pass": passes(previous) and not passes(row),
                }
        for state, previous in old["reference_light_drift"].items():
            drift = current["reference_light_drift"][state]
            comparisons[zone][f"reference-light/{state}"] = {
                "mae_delta": drift - previous, "lost_pass": previous <= 3 < drift,
            }
    return comparisons


def evaluate(base, out, selected, exports, verify_old):
    _, _, _, screen_areas, _ = cohorts(base)["gros"]
    mit_areas = room_masks(base)
    looks, _, _ = read_tables(base / "openstill-look-intake-source")
    grades, scores_by_fixture = {}, {}
    for item in selected:
        target_hash = item.case.target.sha256
        original = checked_rgb(item.case.target.path, target_hash)
        if item.finished_reference:
            desired = checked_rgb(item.finished_reference.path, item.finished_reference.sha256)
            masks = fuji_areas(original, "portrait" if item.name == "fuji-portrait" else item.name)
        else:
            desired = apply_table(original, looks["golden-hour"])
            masks = screen_areas if item.name.startswith("screen-") else mit_areas
        desired = finish_spatial(original, desired, STRENGTH)
        folder = out / "cases" / item.name
        files = exports["outputs"][item.name]
        actual = {role: read_export(folder / f"{role}.png", row["output"], original.shape)
                  for role, row in files.items()}
        old = {role: read_export(item.archive_output / f"{role}.png", row["output"], original.shape)
               for role, row in item.historical.items()}
        identity = read_export(out / f"identity-{target_hash}.png", exports["identities"][target_hash], original.shape)
        same = bool(np.array_equal(identity, original))
        if verify_old and not same:
            raise AssertionError(f"Identity changed for {item.name}")
        if verify_old:
            for role in actual:
                np.testing.assert_array_equal(actual[role], old[role])
        inputs = {role: checked_rgb(photo.path, photo.sha256) for role, photo in item.case.references.items()}
        board = panel(out / f"{item.name}.png", {
            role: {"reference": reference, "target": original, "13": old[role], "candidate": actual[role],
                   "expected": desired if role.endswith("on") else original}
            for role, reference in inputs.items()
        })
        candidate = scores(original, desired, actual, masks)
        baseline = scores(original, desired, old, masks)
        scores_by_fixture[item.name] = {"identity": same, "candidate": candidate, "13": baseline,
                                       "passed": same and all(row["passed"] for row in candidate.values()),
                                       "changes_vs_13": changes(baseline, candidate),
                                       "board": board}
        if item.name.startswith("mit-"):
            grades[item.name] = {label: {role: np.subtract(rgb, desired if role.endswith("on") else original,
                                                          dtype=np.int16) for role, rgb in frames.items()}
                                 for label, frames in (("13", old), ("candidate", actual))}
    room = {}
    for label in ("13", "candidate"):
        first, second = [grades[f"mit-{name}"][label] for name in ("target-base", "target-relit")]
        room[label] = {zone: {role: mae(first[role][mask], second[role][mask]) for role in ROLES}
                       for zone, mask in mit_areas.items()}
    return scores_by_fixture, room


def render(out, selected, factory, reverse):
    cases = {item.name: item.case for item in (reversed(selected) if reverse else selected)}
    if factory is None:
        make = research13
    else:
        module, attribute = factory.split(":", 1)
        make = getattr(import_module(module), attribute)
    out.mkdir()
    with serving(make(out / "session")) as server:
        receipt = export_cases(server, out, cases)
        store = server.store
        receipt["factory"] = factory or "13"
        receipt["engine"] = {"tag": getattr(store, "engine_tag", None),
                             "checkpoint_sha256": getattr(getattr(store, "engine", None), "checkpoint_sha", None)}
    json_to(out / "exports.json", receipt)


def score(base, out, selected):
    receipt = loads((out / "exports.json").read_text(encoding="utf-8"))
    factory = receipt["factory"]
    rendered, room = evaluate(base, out, selected, receipt, factory == "13")
    room_pass = all(value <= 3 for zone in room["candidate"].values() for value in zone.values())
    report = {"protocol_sha256": digest(PROTOCOL), "factory": factory,
              "strength": STRENGTH, "cases": rendered, "mit_target_light_drift": room,
              "mit_target_light_passed": room_pass,
              "all_development_gates_passed": room_pass and all(row["passed"] for row in rendered.values())}
    json_to(out / "results.json", report)


def run(base, out, factory, reverse, phase):
    torch.set_num_threads(2)
    selected = tuple(fixtures(base))
    if phase in ("both", "render"):
        render(out, selected, factory, reverse)
    if phase in ("both", "score"):
        score(base, out, selected)


if __name__ == "__main__":
    parser = ArgumentParser(description=__doc__)
    parser.add_argument("base", type=Path)
    parser.add_argument("out", type=Path)
    parser.add_argument("--factory", help="Trusted local workbench factory in module:callable form")
    parser.add_argument("--reverse", action="store_true")
    parser.add_argument("--phase", choices=("both", "render", "score"), default="both")
    options = parser.parse_args()
    if options.phase == "score" and (options.factory or options.reverse):
        parser.error("Score the frozen exports without --factory or --reverse")
    run(**vars(options))
