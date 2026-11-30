"""Ablate the XY-dependent chroma of the frozen native-size 13-series renderer."""

from argparse import ArgumentParser
from pathlib import Path
from time import monotonic

import numpy as np
import torch

from build_portrait_product_comparison import ARCHIVES
from probe_grade_drift_removal import CHANNELS, evaluate
from probe_gros_local_editor_channel import frozen_json
from probe_gros_local_editor_cross import REGIONS, areas_and_weight
from probe_portrait_author_tonal_edits import LINEAR
from probe_portrait_published_edits import source_areas
from probe_portrait_white_balance_choice import common_interior
from probe_sparks_shared_chroma import LUMA, chroma, render
from probe_target_mirror_chroma import CHECKPOINT, STRENGTH, checked_json, checked_rgb, digest, json_to, panel, save
from probe_warmth_development_workbench import Case, Picture, input_cases, read_export, suite_checks
from run_positional_warmth_trial import read_manifest
from spatial_render import PreparedSpatial, SpatialEngine, finish_spatial


PILOTS = ("skin/3-from-2", "skin/4-from-3")
REGION_FILE = Path(__file__).with_name("gros-local-editor-cross-regions.json")
BUDGET = 300


def xy_mean(grid):
    return grid.mean(dim=(-2, -1), keepdim=True).expand_as(grid).contiguous()


def recolor(baseline, flat):
    y = baseline @ LUMA
    result, compressed = render(chroma(flat, flat @ LUMA), y)
    drift = float(np.abs(result @ LUMA - y).max())
    if drift > .50001:
        raise ValueError("Unexpected luma change after compositing")
    return result, dict(compressed=compressed, max_luma_error=drift,
                        rgb_delta_mae=float(np.abs(np.subtract(result, baseline, dtype=np.int16)).mean()))


def controls():
    field = torch.arange(24, dtype=torch.float64).reshape(1, 1, 2, 3, 4)
    expected = torch.tensor([5.5, 17.5], dtype=field.dtype).reshape(1, 1, 2, 1, 1).expand_as(field)
    torch.testing.assert_close(xy_mean(field), expected, rtol=0, atol=0)
    samples = np.array([[[80, 62, 57], [220, 223, 231], [255, 255, 255], [0, 0, 0]]], dtype=np.uint8)
    np.testing.assert_array_equal(recolor(samples, samples)[0], samples)


def paint(engine, target, reference, old, diagnostic=False):
    prepared = engine.prepare(target, reference)
    native = finish_spatial(target, prepared.apply(target), STRENGTH)
    if not np.array_equal(old, native):
        raise ValueError(f"13 replay differs at {np.count_nonzero(old != native)} channel values")
    averaged = PreparedSpatial(engine, xy_mean(prepared.grid), prepared.diagnostics)
    flat = finish_spatial(target, averaged.apply(target), STRENGTH)
    result, statistics = recolor(old, flat)
    pre = None
    if diagnostic:
        proposed = flat.astype(float) + ((old @ LUMA) - (flat @ LUMA))[..., None]
        pre = (flat, np.any((proposed < -1e-7) | (proposed > 255 + 1e-7), axis=-1))
    return result, statistics, pre


def render_case(engine, out, archive, receipt, name, case, deadline):
    target = checked_rgb(case.target.path, case.target.sha256)
    if receipt["targets"][name] != case.target.sha256:
        raise ValueError(f"Target mismatch: {name}")
    old_images, new_images, refs, records = {}, {}, {}, {}
    diagnostic = {}
    folder = out / name
    folder.mkdir(parents=True)
    for role, ref in case.references.items():
        if monotonic() > deadline:
            raise TimeoutError("Exceeded the frozen grid trial budget")
        row = receipt["outputs"][name][role]
        if row["reference"] != ref.sha256 or row["analysis"]["method"] != "grid":
            raise ValueError(f"Input identity or route mismatch: {name}/{role}")
        if row["analysis"]["model"] != "4606d1ded313fab16be9b22d635c14e230044668fe730dbe66e55822c0950e9c":
            raise ValueError("Unexpected baseline workbench model identity")
        before = read_export(archive / "13/cases" / name / f"{role}.png", row["output"], target.shape)
        ref_image = checked_rgb(ref.path, ref.sha256)
        after, diagnostics, pre = paint(engine, target, ref_image, before,
                                        name in PILOTS and role in ("cold-off", "warm-off"))
        if pre is not None:
            diagnostic[role] = pre
        records[role] = dict(diagnostics, sha256=save(folder / f"{role}.png", after), baseline=row["output"])
        old_images[role], new_images[role], refs[role] = before, after, ref_image
    return target, {"baseline": old_images, "flat_chroma": new_images}, refs, records, diagnostic


def pilot(case, target, frames, bounds, diagnostic):
    regions, _ = areas_and_weight(bounds[case.split("/")[1].split("-from-")[0]], bounds["screen"])
    metrics = {}
    pre_cold, limit_cold = diagnostic["cold-off"]
    pre_warm, limit_warm = diagnostic["warm-off"]
    uncompressed = ~(limit_cold | limit_warm)
    pre = np.subtract(pre_warm, pre_cold, dtype=np.int16)
    for name, images in frames.items():
        cold, warm = images["cold-off"], images["warm-off"]
        delta = np.subtract(warm, cold, dtype=np.int16)
        drift = {state: np.abs(np.subtract(image, target, dtype=np.int16))
                 for state, image in (("cold", cold), ("warm", warm))}
        color_error = np.abs(chroma(delta, delta @ LUMA)).mean(axis=-1)
        metrics[name] = {}
        for area, mask in regions.items():
            if area == "whole":
                continue
            usable = uncompressed & mask
            metrics[name][area] = dict(switch_chroma=float(color_error[mask].mean()),
                                      uncompressed_coverage=float(uncompressed[mask].mean()),
                                      switch_uncompressed=float(color_error[usable].mean()) if usable.any() else None,
                                      relative_rgb={key: float(value[mask].mean()) for key, value in drift.items()})
            if name == "flat_chroma":
                metrics[name][area]["switch_before_compression"] = float(np.abs(chroma(pre[mask], pre[mask] @ LUMA)).mean())
    return metrics


def warmth_readout(states, selected):
    if not selected.any():
        return None
    before, after = states["window"][selected], states["wall"][selected]
    change = np.subtract(after, before, dtype=np.int16)
    rb = float(np.median(change[:, 0] - change[:, 2]))
    lit, unlit = LINEAR[after], LINEAR[before]
    eligible = (lit.sum(axis=1) > 0) & (unlit.sum(axis=1) > 0)
    lit, unlit = lit[eligible], unlit[eligible]
    shift = lit / lit.sum(axis=1, keepdims=True) - unlit / unlit.sum(axis=1, keepdims=True)
    linear_rb = float(np.median(shift[:, 0] - shift[:, 2])) if eligible.any() else None
    return dict(rb=rb, linear_rb=linear_rb, pixels=int(selected.sum()), linear_pixels=int(eligible.sum()))


def authors(engine, base, out, bounds, deadline):
    folder, identity, report = ARCHIVES["authored"]
    archive = base / folder
    study = checked_json(archive / "results.json", report)
    if study["exports"] != identity:
        raise ValueError("Authored study receipt differs")
    receipt = checked_json(archive / "exports.json", identity)["13"]
    comparisons, records = {}, {}
    for name in ("gros", "linus"):
        target = Picture(archive / "inputs" / f"{name}.png", receipt["targets"][name])
        refs = {role: Picture(archive / "inputs" / f"{role}.png", receipt["outputs"][name][role]["reference"])
                for role in ("window", "wall")}
        original, frames, images, records[name], _ = render_case(engine, out, archive, receipt, name,
                                                                  Case(target, refs, {}), deadline)
        masks = areas_and_weight(bounds["3"], bounds["screen"])[0] if name == "gros" else source_areas(original)
        common = common_interior(*(img for arm in frames.values() for img in arm.values()))
        fixed = common_interior(*frames["baseline"].values())
        measured = {}
        for region, mask in masks.items():
            if not region.startswith("cheek"):
                continue
            selected = common & mask
            support = float(common[mask].mean())
            measured[region] = dict(common_coverage=support, base_coverage=float(fixed[mask].mean()),
                                    fixed={}, excluded={}, all_pixels={})
            for arm, states in frames.items():
                measured[region][arm] = warmth_readout(states, selected)
                measured[region]["fixed"][arm] = warmth_readout(states, fixed & mask)
                measured[region]["excluded"][arm] = warmth_readout(states, fixed & mask & ~common)
                measured[region]["all_pixels"][arm] = warmth_readout(states, mask)
        comparisons[name] = measured
        panel(out / f"{name}.png", {"target": {"original": original}, "reference": images, **frames})
    return comparisons, records


def decide(pilots, author, groups):
    less_chroma = True
    no_new_drift = True
    for regions in pilots.values():
        before, after = regions["baseline"], regions["flat_chroma"]
        for zone, old in before.items():
            new = after[zone]
            if zone.startswith("cheek"):
                less_chroma &= old["switch_chroma"] > 0 and new["switch_chroma"] <= .75 * old["switch_chroma"]
            no_new_drift &= all(new["relative_rgb"][state] <= value + 1 for state, value in old["relative_rgb"].items())
    retained = [zone["common_coverage"] >= .5 and zone["flat_chroma"]["linear_rb"] > 0
                and zone["baseline"]["linear_rb"] > 0 and zone["flat_chroma"]["rb"] >= zone["baseline"]["rb"] - 1
                for zones in author.values() for zone in zones.values()]
    return dict(cheeks_reduce_25_percent=less_chroma, no_new_drift_above_one=no_new_drift,
                warming_retained=len(retained) == 3 and all(retained),
                new_complete=any(group["flat_chroma_passed"] and not group["baseline_passed"] for group in groups.values()),
                no_gate_lost=not any(group["lost"] for group in groups.values()))


def run(base, out):
    deadline = monotonic() + BUDGET
    controls()
    torch.set_num_threads(4)
    if STRENGTH != .8:
        raise ValueError("Expected 80 percent strength")
    base = base.absolute()
    manifest = read_manifest()
    archives = {name: (base / folder, checked_json(base / folder / "results.json", identity))
                for name, (folder, identity) in CHANNELS.items()}
    cases = input_cases(base, archives, manifest)
    directory, identity, history = ARCHIVES["lamp"]
    archive = base / directory
    baseline = checked_json(archive / "results.json", history)
    if baseline["strength"] != STRENGTH or baseline["output_receipt"] != identity:
        raise ValueError("Workbench result and receipt disagree")
    receipt = checked_json(archive / "exports.json", identity)["13"]
    engine = SpatialEngine("multiref-v1")
    if engine.checkpoint_sha != CHECKPOINT or CHECKPOINT != baseline["baselines"]["13"]:
        raise ValueError("Wrong frozen 13-series checkpoint")
    bounds = frozen_json(REGION_FILE, REGIONS)
    out.mkdir()
    records, pilots, groups, identities = {}, {}, {}, {}
    for name, case in cases.items():
        target, frames, refs, records[name], diagnostic = render_case(engine, out / "workbench", archive,
                                                                      receipt, name, case, deadline)
        if case.target.sha256 not in identities:
            saved = read_export(archive / "13" / f"identity-{case.target.sha256}.png",
                                receipt["identities"][case.target.sha256], target.shape)
            np.testing.assert_array_equal(saved, target)
            # The unchanged workbench checks identical decoded RGB before invoking a color renderer.
            identities[case.target.sha256] = save(out / f"identity-{case.target.sha256}.png", target)
        regions, expected = evaluate(name, base, target, frames, manifest, archives)
        suite = name.split("/")[0]
        checked = {arm: suite_checks(suite, values) for arm, values in regions.items()}
        old, new = checked["baseline"], checked["flat_chroma"]
        if old.keys() != new.keys() or regions["baseline"] != baseline["cases"][name]["regions"]["13"]:
            raise ValueError(f"Baseline scoring did not reproduce: {name}")
        groups[name] = dict(baseline_passed=all(row["passed"] for row in regions["baseline"].values()),
                            flat_chroma_passed=all(row["passed"] for row in regions["flat_chroma"].values()),
                            gained=[item for item in old if new[item] and not old[item]],
                            lost=[item for item in old if old[item] and not new[item]],
                            regions=regions["flat_chroma"])
        if name in PILOTS:
            pilots[name] = pilot(name, target, frames, bounds, diagnostic)
        if name in {*PILOTS, "wall/mit", "film/01-from-02", "neg/mit-2"}:
            panel(out / "workbench" / name / "comparison.png",
                  {"target": {"original": target, "expected": expected}, "reference": refs, **frames})
        print(name, flush=True)
    warmth, authored_records = authors(engine, base, out / "authored", bounds, deadline)
    gates = decide(pilots, warmth, groups)
    if monotonic() > deadline:
        raise TimeoutError("Exceeded the frozen grid trial budget")
    script = Path(__file__)
    result = dict(checkpoint=CHECKPOINT, baseline_receipt=identity, strength=STRENGTH, script=digest(script),
                  protocol=digest(script.with_name("xy-grid-chroma-protocol.md")), groups=groups, pilot=pilots,
                  warmth=warmth, images=records, authored_images=authored_records, identities=identities, gates=gates)
    json_to(out / "results.json", result)
    print(gates, flush=True)


if __name__ == "__main__":
    parser = ArgumentParser(description=__doc__)
    parser.add_argument("base", type=Path)
    parser.add_argument("out", type=Path)
    args = parser.parse_args()
    run(args.base, args.out)
