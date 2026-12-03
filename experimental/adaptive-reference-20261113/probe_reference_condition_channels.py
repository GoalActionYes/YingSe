"""Replay separate Y, Cb and Cr changes on frozen real-reference exports."""
from argparse import ArgumentParser
from dataclasses import dataclass
from pathlib import Path

import numpy as np
import torch

from probe_global_warm_light_look_overlap import cohorts, mae
from probe_lutbench_shared_look_coverage import measure
from probe_openstill_look_intake import apply_table, read_tables
from probe_target_mirror_chroma import STRENGTH, checked_json, checked_rgb, digest, json_to, panel, save
from probe_warmth_development_workbench import Case, Picture, read_export
from spatial_render import PreparedSpatial, SpatialEngine, finish_spatial
from training_checks import finite_output
from verify_real_reference_regression import Fixture, fixtures, fuji_areas, passes, room_masks


PROTOCOL = Path(__file__).with_name("reference-condition-channel-protocol.md")
PIXEL_ARCHIVE = "03679112688842ed4873637b23f34dcd80d0d9ac937b5c54736ac0ed65be303b"
CHECKPOINT = "d8d8e6727a44100e6fedb11b605a17e33afc675de7448d4ebcf6d24d492ad4c9"
CHANNELS = ("Y", "Cb", "Cr")
BASE, FULL = "none", "Y-Cb-Cr"
MASKS = {
    BASE: (False, False, False),
    "Y": (True, False, False),
    "Cb": (False, True, False),
    "Cr": (False, False, True),
    "Y-Cb": (True, True, False),
    "Y-Cr": (True, False, True),
    "Cb-Cr": (False, True, True),
    FULL: (True, True, True),
}


@dataclass(frozen=True)
class Transition:
    key: str
    item: Fixture
    before: str
    after: str
    edit: bool


def selected(base):
    fixed = {"fuji-portrait", "screen-zoom_video2", "mit-target-base"}
    cases = [item for item in fixtures(base) if item.name in fixed]
    root = base / "pixel-cube-publication-a"
    archive = checked_json(root / "exports.json", PIXEL_ARCHIVE)
    rows = archive["outputs"]["f12-2"]
    target = Picture(root / "target.png", archive["targets"]["f12-2"])
    refs = {role: Picture(root / f"f12-2-{role}.png", row["reference"]) for role, row in rows.items()}
    cases.append(Fixture("pixel-f12-2", Case(target, refs, {}), rows, root / "cases" / "f12-2"))
    for item in cases:
        if "off" in item.case.references:
            yield Transition(f"{item.name}-edit", item, "off", "on", True)
        else:
            for lamp in ("base", "captured"):
                yield Transition(f"{item.name}-{lamp}-edit", item, f"{lamp}-off", f"{lamp}-on", True)
            yield Transition(f"{item.name}-capture", item, "base-off", "captured-off", False)


def load(photo):
    return checked_rgb(photo.path, photo.sha256)


def prepare(engine, photo):
    return engine.api["batch_histogram_1D"](engine.api["srgb_to_ycbcr"](engine.analysis(photo)))


@torch.inference_mode()
def export(engine, case, out, reverse):
    item = case.item
    target = load(item.case.target)
    base, changed = [prepare(engine, load(item.case.references[role])) for role in (case.before, case.after)]
    target_hist = prepare(engine, target)
    low = engine.api["TF"].resize(engine.analysis(target), (64, 64), antialias=True)
    records = {}
    folder = out / case.key
    folder.mkdir()
    for label in sorted(MASKS, reverse=reverse):
        mask = torch.tensor(MASKS[label], device=engine.device).view(1, 3, 1)
        condition = torch.where(mask, changed, base)
        grid = engine.api["lowpass"](engine.model.apply_grid(low, torch.cat((target_hist, condition), dim=1)))
        finite_output(grid, (1, 13, 8, 16, 16))
        frame = finish_spatial(target, PreparedSpatial(engine, grid, {}).apply(target), STRENGTH)
        role = {BASE: case.before, FULL: case.after}.get(label)
        if role is not None:
            archived = read_export(item.archive_output / f"{role}.png", item.historical[role]["output"], target.shape)
            np.testing.assert_array_equal(frame, archived, err_msg=f"Could not reproduce {case.key}/{label}")
        records[label] = save(folder / f"{label}.png", frame)
    delta = (changed - base).abs().sum((0, 2)).tolist()
    return {"exports": records, "histogram_l1": dict(zip(CHANNELS, delta, strict=True))}


def summarize(base, out, cases, exports):
    tables, _, _ = read_tables(base / "openstill-look-intake-source")
    _, _, _, indoor_areas, _ = cohorts(base)["gros"]
    wall_areas = room_masks(base)
    results = {}
    for case in cases:
        target = load(case.item.case.target)
        if case.item.finished_reference:
            want = load(case.item.finished_reference)
            areas = fuji_areas(target, "portrait")
        else:
            want = apply_table(target, tables["golden-hour"])
            areas = wall_areas if case.item.name.startswith("mit-") else indoor_areas
        desired = finish_spatial(target, want, STRENGTH)
        files = exports[case.key]["exports"]
        frames = {name: read_export(out / case.key / f"{name}.png", checksum, target.shape)
                  for name, checksum in sorted(files.items())}
        baseline = frames[BASE]
        if case.edit:
            checks = {label: {name: measure(frame, target, desired, area, before=baseline)
                              for name, area in areas.items()} for label, frame in frames.items()}
            passed = [label for label, scores in checks.items() if all(passes(row) for row in scores.values())]
        else:
            checks = {label: {name: mae(frame[area], baseline[area]) for name, area in areas.items()}
                      for label, frame in frames.items()}
            passed = [label for label, scores in checks.items() if all(value <= 3 for value in scores.values())]
        interaction = frames[FULL].astype(np.int16) - baseline.astype(np.int16)
        for label in CHANNELS:
            interaction -= frames[label].astype(np.int16) - baseline.astype(np.int16)
        views = {
            "full": {"reference before": load(case.item.case.references[case.before]),
                     "reference after": load(case.item.case.references[case.after]),
                     "13 before": baseline, "13 after": frames[FULL], "expected": desired if case.edit else target},
            "partial": {label: frames[label] for label in ("Y", "Cb", "Cr", "Cb-Cr")},
        }
        board = panel(out / f"{case.key}.png", views)
        results[case.key] = {"edit": case.edit, "checks": checks, "passing": passed,
                             "interaction_mae": {name: float(np.abs(interaction[area]).mean())
                                                 for name, area in areas.items()}, "board": board}
    return results


def run(base, out, reverse):
    torch.set_num_threads(2)
    engine = SpatialEngine("multiref-v1")
    if engine.checkpoint_sha != CHECKPOINT:
        raise ValueError("Unexpected checkpoint")
    cases = sorted(selected(base), key=lambda case: case.key)
    out.mkdir()
    records = {}
    for case in reversed(cases) if reverse else cases:
        print(case.key, flush=True)
        records[case.key] = export(engine, case, out, reverse)
    json_to(out / "exports.json", records)
    result = summarize(base, out, cases, records)
    json_to(out / "results.json", {"protocol": digest(PROTOCOL), "checkpoint": CHECKPOINT,
                                   "pixel_exports_sha256": PIXEL_ARCHIVE, "results": result})


if __name__ == "__main__":
    cli = ArgumentParser(description=__doc__)
    cli.add_argument("base", type=Path)
    cli.add_argument("out", type=Path)
    cli.add_argument("--reverse", action="store_true")
    run(**vars(cli.parse_args()))
