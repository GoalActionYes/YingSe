"""Replay Laval with a frozen optical-margin support intervention."""
from argparse import ArgumentParser
from pathlib import Path
from time import monotonic

import cv2
import numpy as np
from PIL import Image
import torch

from probe_coincident_light_edit import source_targets
from probe_gros_film_b_cross import LIGHTS, score
from probe_laval_film_b_workbench import TARGETS
from probe_matched_wall_warmth_workbench import target_areas
from probe_target_mirror_chroma import CHECKPOINT, STRENGTH, checked_json, checked_rgb, digest, json_to, panel, save
from spatial_render import PreparedSpatial, SpatialEngine, finish_spatial
from training_checks import finite_output
from triplet_color import to_srgb


PREVIOUS = "7da634f640ea48c230071b3dc413a6de280dfba100fb9b6eb07288b454dbbc23"
ARMS = ("full", "corner", "equal_count")


def support_masks(anchor):
    dark = (anchor.max(axis=2) <= 16).astype(np.uint8)
    _, labels = cv2.connectedComponents(dark, connectivity=4)
    corners = set(labels[[0, 0, -1, -1], [0, -1, 0, -1]]) - {0}
    remove = np.isin(labels, list(corners))
    count = int(remove.sum())
    if not 0.01 <= count / remove.size < 0.20:
        raise ValueError(f"Ineligible dark corner coverage: {count}/{remove.size}")
    eligible = np.flatnonzero(~remove.ravel())
    control = np.ones(remove.size, dtype=bool)
    ranks = np.arange(count, dtype=np.int64) * eligible.size // count
    control[eligible[ranks]] = False
    return dict(full=np.ones_like(remove), corner=~remove, equal_count=control.reshape(remove.shape))


def distribution(engine, ycbcr, mask):
    chosen = torch.as_tensor(mask.ravel(), device=engine.device)
    values = ycbcr.flatten(2)[:, :, chosen].unsqueeze(2)
    return engine.api["batch_histogram_1D"](values)


def prepare_references(root, receipt, engine, out):
    files = receipt["13"]["outputs"][TARGETS[0]]
    sources = {role: checked_rgb(root / "reference" / f"{role}.png", row["reference"])
               for role, row in files.items()}
    cv2.setNumThreads(1)
    anchor = np.asarray(Image.fromarray(sources["cold-off"]).resize((256, 256), Image.Resampling.BILINEAR))
    masks = support_masks(anchor)
    receipt = {arm: dict(removed=int((~mask).sum()),
                         support_sha=save(out / f"support-{arm}.png", mask.astype(np.uint8) * 255))
               for arm, mask in masks.items()}
    histograms, changes = {}, {}
    for role, pixels in sources.items():
        values = engine.api["srgb_to_ycbcr"](engine.analysis(pixels))
        histograms[role] = {arm: distribution(engine, values, mask) for arm, mask in masks.items()}
        hist = histograms[role]
        if not torch.equal(hist["full"], engine.api["batch_histogram_1D"](values)):
            raise ValueError("Full support did not reproduce the reference histogram")
        changes[role] = {arm: ((value - hist["full"]).abs().sum(2)/2)[0].cpu().tolist()
                         for arm, value in hist.items()}
    return sources, histograms, dict(masks=receipt, histogram_total_variation=changes)


def actual_frame(engine, target, low, hist):
    grid = engine.api["lowpass"](engine.model.apply_grid(low, hist))
    finite_output(grid, (1, 13, 8, 16, 16))
    graded = PreparedSpatial(engine, grid.detach(), {}).apply(target)
    return finish_spatial(target, graded, STRENGTH)


def export(out, root, targets, engine, histograms, receipt, deadline):
    files = {}
    for name, (_, _, _, path, original) in targets.items():
        with Image.open(path) as img:
            normalized, _ = to_srgb(img.convert("RGB"))
            target = np.asarray(normalized)
        if not np.array_equal(original, target):
            raise ValueError("Target color preparation differs from the scored target")
        content = engine.analysis(target)
        hc = engine.api["batch_histogram_1D"](engine.api["srgb_to_ycbcr"](content))
        low = engine.api["TF"].resize(content, (64, 64), antialias=True)
        folder = out / name
        folder.mkdir()
        files[name] = {arm: {} for arm in ARMS}
        for role, choices in histograms.items():
            historical = root / "13" / "cases" / name / f"{role}.png"
            previous = checked_rgb(historical, receipt["13"]["outputs"][name][role]["output"])
            for arm, h in choices.items():
                if monotonic() > deadline:
                    raise TimeoutError("Optical-margin experiment exceeded 150 seconds")
                frame = actual_frame(engine, target, low, torch.cat((hc, h), dim=1))
                if arm == "full" and not np.array_equal(frame, previous):
                    raise ValueError(f"Bridge did not match workspace output {name}/{role}")
                files[name][arm][role] = save(folder / f"{arm}-{role}.png", frame)
        print(name, "full workbench bridge verified", flush=True)
    return files


def measure(out, root, cases, sources, files):
    rows = {}
    for name, (family, _, scene, _, original) in cases.items():
        folder = out / name
        expected = checked_rgb(root / "comparison" / name / "expected.png", files["expected"][name])
        areas = target_areas(original, scene, family == "gros")
        areas["whole"] = np.ones(original.shape[:2], dtype=bool)
        sheets = {"target": {"original": original, "expected": expected}, "reference": sources}
        rows[name] = {}
        for arm, hashes in files["outputs"][name].items():
            photos = {role: checked_rgb(folder / f"{arm}-{role}.png", sha) for role, sha in hashes.items()}
            grouped = {light: {state: photos[f"{light}-{state}"] for state in ("off", "on")}
                       for light in LIGHTS}
            regions = score(original, expected, grouped, areas)
            if arm == "full" and regions != files["old_scores"][name]:
                raise ValueError("Bridge does not reproduce regional scores")
            rows[name][arm] = dict(passed=all(row["passed"] for row in regions.values()), regions=regions)
            sheets[arm] = photos
        rows[name]["board"] = panel(folder / "comparison.png", sheets)
    return rows


@torch.inference_mode()
def run(base, out):
    deadline = monotonic() + 150
    torch.set_num_threads(4)
    root = base / "laval-film-b-workbench-lf"
    previous = checked_json(root / "results.json", PREVIOUS)
    receipt = checked_json(root / "exports.json", previous["receipt"])
    engine = SpatialEngine("multiref-v1")
    if engine.checkpoint_sha != CHECKPOINT or STRENGTH != .8:
        raise ValueError("Changed rendering conditions")
    targets = source_targets(base)
    targets = {name: targets[name] for name in TARGETS}
    out.mkdir()
    sources, histograms, diagnostics = prepare_references(root, receipt, engine, out)
    outputs = export(out, root, targets, engine, histograms, receipt, deadline)
    json_to(out / "exports.json", outputs)
    files = dict(outputs=outputs,
                 expected={name: row["expected"] for name, row in previous["cases"].items()},
                 old_scores={name: row["workbenches"]["13"]["regions"] for name, row in previous["cases"].items()})
    identical = {name: previous["cases"][name]["workbenches"]["13"]["identical"] for name in targets}
    if not all(identical.values()):
        raise ValueError("The frozen workbench failed its same-image check")
    results = measure(out, root, targets, sources, files)
    script = Path(__file__)
    json_to(out / "results.json", dict(previous=PREVIOUS, script=digest(script),
            protocol=digest(script.with_name("laval-optical-margin-protocol.md")),
            checkpoint=CHECKPOINT, strength=STRENGTH, frozen_workbench_identity=identical,
            observations=diagnostics, outputs=outputs, targets=results))
    print({name: {arm: result[arm]["passed"] for arm in ARMS} for name, result in results.items()}, flush=True)


if __name__ == "__main__":
    parser = ArgumentParser(description=__doc__)
    parser.add_argument("base", type=Path)
    parser.add_argument("out", type=Path)
    run(**vars(parser.parse_args()))