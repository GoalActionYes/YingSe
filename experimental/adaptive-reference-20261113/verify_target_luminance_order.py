"""Independently verify a target-brightness ordering study from its PNGs."""

from argparse import ArgumentParser
from pathlib import Path

import numpy as np

from probe_cross_source_output_direction import inputs
from probe_gros_local_editor_channel import frozen_json
from probe_gros_local_editor_cross import REGIONS, areas_and_weight
from probe_playraw_flash_room import read
from probe_portrait_manual_reach import ORIGINAL_EXPORTS
from probe_portrait_published_edits import source_areas
from probe_target_luminance_order import STRENGTH, WHITE_BALANCE
from probe_target_mirror_chroma import checked_json, digest, json_to
from probe_warmth_development_workbench import read_export
from spatial_render import finish_spatial
from verify_cross_source_output_direction import files


WEIGHTS = np.array([2126, 7152, 722], dtype=np.int32)


def codes(image):
    return np.einsum("...i,i->...", image.astype(np.int32), WEIGHTS).ravel()


def verify_frame(original, graded, actual, receipt):
    before = np.sort(codes(graded))
    result = codes(actual)
    distribution = np.abs(before - np.sort(result)).mean() / 10000.
    np.testing.assert_allclose(distribution, receipt["distribution_mae"], atol=1e-11, rtol=0)
    if np.array_equal(original, graded):
        np.testing.assert_array_equal(actual, original)
    else:
        _, target_groups, counts = np.unique(codes(original), return_inverse=True, return_counts=True)
        boundaries = np.r_[0, np.cumsum(counts)]
        tally = np.r_[0, np.cumsum(before, dtype=np.int64)]
        assigned = np.diff(tally[boundaries]) / counts
        ideal = assigned[target_groups]
        np.testing.assert_allclose(np.abs(result - ideal).max()/10000., receipt["quantization_max"], atol=1e-10)
        assert receipt["quantization_max"] <= .50001
    return distribution


def verify(base, first, second, receipt):
    checksums = files(first)
    if checksums != files(second):
        raise ValueError("The target brightness results did not reproduce")
    result = checked_json(first / "results.json", checksums[Path("results.json")])
    generated = checked_json(first / "renders.json", result["renders"])
    fixed_archive = base / "partial-palette-transport-a"
    history = checked_json(fixed_archive / "exports.json", ORIGINAL_EXPORTS)
    fixtures, fixed, provenance = inputs(base, history)
    assert generated["inputs"] == provenance
    outputs = generated["outputs"]
    errors = []
    for family, actuals in outputs["fixed"].items():
        data = fixed[family]
        target = data["target"]
        for role, registered in actuals.items():
            baseline = data["same"] if role == "same" else data["output"][role]
            path = first / "fixed" / family / f"{role}.png"
            actual = read_export(path, registered["sha256"], target.shape)
            errors.append(verify_frame(target, baseline, actual, registered))
    author = base / "portrait-white-balance-choice-a"
    study = checked_json(author / "results.json", WHITE_BALANCE)
    old = checked_json(author / "exports.json", study["exports"])["13"]
    for family, frames in outputs["author"].items():
        archive = old["outputs"][family]
        target = read_export(author / "inputs" / f"{family}.png", old["targets"][family], tuple(archive["window"]["shape"]))
        rendered, baseline = {}, {}
        for role, item in frames.items():
            baseline[role] = read_export(author / "13/cases" / family / f"{role}.png", archive[role]["output"], target.shape)
            rendered[role] = read_export(first / "author" / family / f"{role}.png", item["sha256"], target.shape)
            errors.append(verify_frame(target, baseline[role], rendered[role], item))
        masks = fixtures[family][3] if family == "gros" else source_areas(target)
        for name, mask in masks.items():
            for mode, variants in (("13", baseline), ("order", rendered)):
                recorded = result["authored"][family]["areas"][name][mode]
                drift = (codes(variants["window"][mask])-codes(target[mask]))/10000.
                diff = variants["wall"][mask].astype(np.int16) - variants["window"][mask]
                np.testing.assert_allclose([np.median(drift), np.median(diff[:, 0]-diff[:, 2])],
                                           [recorded["luma_drift"], recorded["warm_red_blue"]], atol=1e-10)
    regions = frozen_json(Path(__file__).with_name("gros-local-editor-cross-regions.json"), REGIONS)
    for family, frames in outputs["local"].items():
        directory = base / "gros-author-tone-switch-v1" / family / "target"
        target, _, _ = read(directory / "editor-off.png", False)
        painted, _, _ = read(directory / "editor-on.png", False)
        intended = finish_spatial(target, painted, STRENGTH)
        item = frames["on"]
        actual = read_export(first / "local" / family / "on.png", item["sha256"], target.shape)
        errors.append(verify_frame(target, intended, actual, item))
        masks, _ = areas_and_weight(regions[family], regions["screen"])
        right = masks["cheek_right"]
        desired = (codes(intended[right])-codes(target[right])).astype(float)
        change = (codes(actual[right])-codes(target[right])).astype(float)
        np.testing.assert_allclose((change@desired)/(desired@desired), result["local"][family]["projection"], atol=1e-10)
    compact_groups = {family: {style: {k: row[k] for k in ("arms", "gained", "lost")}
                               for style, row in modes.items()} for family, modes in result["fixed"].items()}
    json_to(receipt, dict(report=checksums[Path("results.json")], renders=result["renders"], protocol=result["protocol"],
                          script=result["script"], verifier=digest(Path(__file__)), matching_files=len(checksums),
                          verified_renders=len(errors), worst_distribution_mae=max(errors), checks=result["checks"],
                          passed=result["passed"], groups=compact_groups, authored=result["authored"], local=result["local"]))
    print(f"Verified {len(checksums)} artifacts and {len(errors)} brightness distributions.")


if __name__ == "__main__":
    parser = ArgumentParser(description=__doc__)
    for name in ("base", "first", "second", "receipt"):
        parser.add_argument(name, type=Path)
    args = parser.parse_args()
    verify(args.base, args.first, args.second, args.receipt)
