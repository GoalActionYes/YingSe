"""Render a fixed film look across two recorded lighting states in the workbench."""
from argparse import ArgumentParser
from pathlib import Path

import numpy as np
import torch

from probe_arri_sdr_renderability import transforms
from probe_arri_shared_look import converted, quantize
from probe_coincident_light_edit import source_targets
from probe_gros_film_b_cross import FILM, LIGHTS, error, score
from probe_gros_local_editor_channel import serving
from probe_matched_wall_warmth_workbench import target_areas
from probe_target_mirror_chroma import CHECKPOINT, STRENGTH, checked_rgb, digest, json_to, panel, save
from probe_warmth_development_workbench import (
    STABLE_SHA,
    Case,
    Picture,
    export_cases,
    read_export,
    record_routes,
    research13,
    stable,
)
from spatial_render import finish_spatial


SOURCES = {
    "cold": ("5500-ldr_6.jpg", "04758320d4abfa2fd4c69dfe1f1fa6fb7f3cd95ffc846e33ba347c3403f856ad"),
    "warm": ("4000-ldr_6.jpg", "a596c9917e384596624f3713b50521be80f0e120b5ec2f9dda8299fd9290f4f9"),
}
TARGETS = ("mit-everett_living2", "gros-2")


def apply_film(rgb, colors):
    display, inverse, film = colors
    log = converted(rgb.astype(np.float32) / 255, inverse)
    replay = quantize(converted(log, display))
    styled = converted(converted(log, film), display)
    final = quantize(styled)
    maximum = int(np.abs(replay.astype(np.int16) - rgb).max())
    mean = error(replay, rgb)
    effect = error(final, rgb)
    return final, dict(
        admitted=maximum <= 1 and mean <= .05 and effect >= 1,
        roundtrip_max=maximum,
        roundtrip_mae=mean,
        style_mae=effect,
        clip_fraction=float(((styled < 0) | (styled > 1)).any(axis=-1).mean()),
    )


def freeze_references(base, out, colors):
    folder = out / "reference"
    folder.mkdir()
    photos, pictures, notes = {}, {}, {}
    for light, (name, sha256) in SOURCES.items():
        source = base / "laval-architecture-wall-v1" / name
        original = checked_rgb(source, sha256)
        if original.shape != (1200, 1600, 3) or original.dtype != np.uint8:
            raise ValueError("Unexpected published reference geometry")
        styled, admission = apply_film(original, colors)
        notes[light] = dict(admission, source=sha256, filename=name)
        for state, rgb in (("off", original), ("on", styled)):
            key = f"{light}-{state}"
            path = folder / f"{key}.png"
            pictures[key] = Picture(path, save(path, rgb))
            photos[key] = rgb
    return photos, pictures, notes


def measure_case(name, target, colors, references, receipts, out):
    family, _, scene, path, original = target
    authored, target_notes = apply_film(original, colors)
    if not target_notes["admitted"]:
        return dict(target=target_notes, workbenches={})
    expected = finish_spatial(original, authored, STRENGTH)
    areas = target_areas(original, scene, family == "gros")
    areas["whole"] = np.ones(original.shape[:2], dtype=bool)
    sheets = {"target": {"original": original, "expected": expected}, "Laval": references}
    results = {}
    for engine, receipt in receipts.items():
        folder = out / engine
        target_sha = receipt["targets"][name]
        if target_sha != digest(path):
            raise ValueError("Render receipt refers to the wrong source target")
        identity = read_export(folder / f"identity-{target_sha}.png",
                               receipt["identities"][target_sha], original.shape)
        equal = bool(np.array_equal(identity, original))
        states = receipt["outputs"][name]
        predictions = {
            state: read_export(folder / "cases" / name / f"{state}.png", row["output"], original.shape)
            for state, row in states.items()
        }
        grouped = {light: {state: predictions[f"{light}-{state}"] for state in ("off", "on")}
                   for light in LIGHTS}
        regions = score(original, expected, grouped, areas)
        results[engine] = dict(identical=equal,
                               passed=equal and all(row["passed"] for row in regions.values()),
                               regions=regions)
        sheets[engine] = predictions
    scored_dir = out / "comparison" / name
    scored_dir.mkdir(parents=True)
    expected_sha = save(scored_dir / "expected.png", expected)
    board = panel(scored_dir / "comparison.png", sheets)
    return dict(target=target_notes, expected=expected_sha, board=board, workbenches=results)


def run(base, out):
    cube = base / "arri-second-film-assets-v1" / "second-film.cube"
    if digest(cube) != FILM or STRENGTH != .8:
        raise ValueError("Changed Film B or workbench strength")
    torch.set_num_threads(4)
    colors = transforms(cube)
    script = Path(__file__)
    out.mkdir()
    photos, references, reference_notes = freeze_references(base, out, colors)
    report = dict(protocol=digest(script.with_name("laval-film-b-workbench-protocol.md")),
                  script=digest(script), film=FILM, spatial=CHECKPOINT, stable=STABLE_SHA,
                  references=reference_notes, strength=STRENGTH, cases={})
    if all(row["admitted"] for row in reference_notes.values()):
        targets = source_targets(base)
        cases = {name: Case(Picture(targets[name][3], digest(targets[name][3])), references, {})
                 for name in TARGETS}
        receipts = {}
        for engine, factory in (("stable", stable), ("13", research13)):
            folder = out / engine
            folder.mkdir()
            with serving(factory(folder / "session")) as server:
                receipt = export_cases(server, folder, cases)
                record_routes(folder / "session", receipt)
                receipts[engine] = receipt
        json_to(out / "exports.json", receipts)
        report["receipt"] = digest(out / "exports.json")
        report["cases"] = {name: measure_case(name, targets[name], colors, photos, receipts, out)
                           for name in TARGETS}
    json_to(out / "results.json", report)
    print({name: {engine: row["passed"] for engine, row in case["workbenches"].items()}
           for name, case in report["cases"].items()}, flush=True)


if __name__ == "__main__":
    parser = ArgumentParser(description=__doc__)
    parser.add_argument("base", type=Path)
    parser.add_argument("out", type=Path)
    run(**vars(parser.parse_args()))
