"""Evaluate soft automatic color protection of pale material on people."""

from argparse import ArgumentParser
from pathlib import Path
from time import monotonic

import numpy as np
import torch

from background_intervention import LUMA, edit_weight, target_regions
from person_segmenter import CHECKPOINT_SHA, PersonSegmenter
from probe_authored_portrait_axis_limits import cohort
from probe_authored_reference_original_axes import originals
from probe_authored_split_components import reconstruct
from probe_canon_authored_cross_scene import reference_pairs
from probe_darktable_info_balance import output_metrics
from probe_gray_edge_correction import PARENT_SHA
from probe_local_chroma_redistribution import PARENT_REPORT
from probe_local_edit_toggle import ROLES, compare, gates_for, mask_for
from probe_reference_chroma_spread import PARENT, ROOT
from probe_region_neutral_offset import author_baselines
from probe_signature_portrait_opposed_grades import passed_image
from probe_target_mirror_chroma import checked_json, checked_rgb, digest, json_to, panel, save
from probe_warmth_development_workbench import STRENGTH
from spatial_render import finish_spatial


FROZEN = "region-neutral-offset-20261206-a"
PREDICTIONS = "5e61528fdb08bdf707f47e98480d27d690ddd1a789fc311d9b7bed83bd5af5b9"
ARMS = ("local-protect", "same-amount")
PROTOCOL = Path(__file__).with_name("person-neutral-protection-protocol.md")


def chroma(rgb):
    light = np.einsum("...j,j->...", rgb, LUMA)
    return light, rgb - light[..., None]


def protection_weight(source, probability):
    person = ((probability - .2) / .6).clip(0, 1)
    span = ((26 - np.ptp(source, axis=-1)) / 4.).clip(0, 1)
    light = np.einsum("...j,j->...", source, LUMA)
    brightness = ((light - 57.) / 8.).clip(0, 1)
    return person * span * brightness


def protect(source, reference, baseline, weight):
    if np.array_equal(source, reference):
        return dict.fromkeys(ARMS, source), {"identity": True}
    if not weight.any():
        return dict.fromkeys(ARMS, baseline), {"identity": False, "unused": True}
    _, original = chroma(source)
    light, learned = chroma(baseline)
    delta = original - learned
    magnitude = np.abs(delta).mean(axis=-1)
    neutral_total = float((magnitude * weight).sum())
    total = float(magnitude.sum())
    ratio = neutral_total / total if total > 0 else 0.
    frames, notes = {}, {"identity": False, "zero_pixels": int((weight == 0).sum()),
                        "positive_pixels": int((weight > 0).sum()), "uniform_factor": ratio}
    for arm, chosen in zip(ARMS, (weight, np.full(weight.shape, ratio)), strict=True):
        change = delta * chosen[..., None]
        output, gamut = reconstruct(light, learned + change)
        output[chosen == 0] = baseline[chosen == 0]
        actual_y, actual_chroma = chroma(output)
        frames[arm] = output
        notes[arm] = {"requested_colour_change": float(np.abs(change).mean()),
                      "actual_colour_change": float(np.abs(actual_chroma - learned).mean()),
                      "maximum_luma_error": float(np.abs(actual_y - light).max()),
                      "gamut_limited_fraction": gamut,
                      "zero_weight_pixels_unchanged": bool(np.array_equal(output[chosen == 0], baseline[chosen == 0]))}
    return frames, notes


def controls():
    source = np.full((1, 4, 3), 125, dtype=np.uint8)
    frame = source + np.array([12, 2, 25], dtype=np.uint8)
    weight = protection_weight(source, np.array([[1, .5, 0, 0]]))
    variants, stats = protect(source, 255-source, frame, weight)
    assert max(variants["local-protect"][0, 0]) == min(variants["local-protect"][0, 0])
    np.testing.assert_array_equal(variants["local-protect"][:, 2:], frame[:, 2:])
    assert abs(stats["local-protect"]["requested_colour_change"] - stats["same-amount"]["requested_colour_change"]) <= 1e-10
    assert stats["local-protect"]["maximum_luma_error"] <= .50001
    for version in protect(source, source, frame, weight)[0].values():
        np.testing.assert_array_equal(version, source)
    for version in protect(source, 255-source, frame, np.zeros_like(weight))[0].values():
        np.testing.assert_array_equal(version, frame)


def read_inputs(base):
    frozen = checked_json(ROOT / "docs/research/2026-11-18-local-edit-toggle-evidence.json", PARENT_REPORT)["cases"]
    predictions = checked_json(base / FROZEN / "predictions.json", PREDICTIONS)
    standard, sheets = {}, {}
    for case, record in frozen.items():
        folder = base / "local-edit-toggle-v1" / case
        assets = record["files"]
        sheets[case] = folder
        standard[case] = {"target": checked_rgb(folder / "target.png", assets["target.png"]),
                          "references": {role: checked_rgb(folder / f"{role}-reference.png",
                                                           assets[f"{role}-reference.png"]) for role in ROLES},
                          "13": {role: checked_rgb(folder / f"{role}-current13.png",
                                                   assets[f"{role}-current13.png"]) for role in ROLES}}
    src, refs, baseline = originals(base), dict(reference_pairs(base)), author_baselines(base)
    for case in src:
        standard[case] = {"target": src[case], "references": refs[case], "13": baseline[case]}
    for key, record in standard.items():
        record["regional"] = {role: checked_rgb(base / FROZEN / f"{key}-{role}-regional.png",
                                               predictions[key][role]["outputs"]["regional"])
                              for role in record["references"]}
    return standard, frozen, sheets


def predict(all_inputs, out, reverse):
    local_weights = ROOT / ".tools/torch-cache/segmentation/deeplabv3_mobilenet_v3_large-fc3c493d.pth"
    if not local_weights.is_file() or digest(local_weights) != CHECKPOINT_SHA:
        raise ValueError("The frozen segmenter is required locally")
    torch.set_num_threads(4)
    torch.backends.cuda.matmul.allow_tf32 = False
    torch.backends.cudnn.allow_tf32 = False
    segmenter = PersonSegmenter("cuda")
    index = {}
    for key in sorted(all_inputs, reverse=reverse):
        row = all_inputs[key]
        source = row["target"]
        probability, _ = segmenter.predict(source)
        weight = protection_weight(source, probability)
        variants, _ = protect(source, source, 255 - source, weight)
        for image in variants.values():
            np.testing.assert_array_equal(image, source)
        index[key] = {}
        for role, ref in row["references"].items():
            frames, diagnostics = protect(source, ref, row["regional"][role], weight)
            index[key][role] = {"diagnostics": diagnostics, "pngs": {
                kind: save(out / f"{key}-{role}-{kind}.png", frame) for kind, frame in frames.items()}}
    return dict(sorted(index.items()))


def saved_versions(out, key, scene, index):
    versions = {name: scene[name] for name in ("13", "regional")}
    for method in ARMS:
        versions[method] = {role: checked_rgb(out / f"{key}-{role}-{method}.png", row["pngs"][method])
                            for role, row in index[key].items()}
    return versions


def score_controls(out, data, index, frozen, folders):
    parent = {row["pair"]: row for row in checked_json(PARENT / "results.json", PARENT_SHA)["cases"]}
    reports, boards = {}, {}
    for key, record in sorted(frozen.items()):
        source = data[key]["target"]
        human, ref_human = (mask_for(parent[key], ident) for ident in key.split("-"))
        frame_masks = tuple(edit_weight(mask, 1)[0] if mask.any() else np.zeros(mask.shape)
                            for mask in (human, ref_human))
        areas = target_regions(source, human)
        areas.update(edited_core=frame_masks[0] == 1, untouched=frame_masks[0] == 0,
                     neutral_person=human & areas["neutral_proxy"],
                     neutral_edited=(frame_masks[0] == 1) & areas["neutral_proxy"])
        wanted = {role: checked_rgb(folders[key] / f"{role}-expected.png", record["files"][f"{role}-expected.png"])
                  for role in ROLES}
        versions = saved_versions(out, key, data[key], index)
        reports[key] = {}
        for method, frames in versions.items():
            stats = compare(frames, wanted, areas)
            checks = gates_for(stats, frames, (human, ref_human), frame_masks)
            reports[key][method] = {"metrics": stats, "gates": checks}
        boards[key] = {**{method: frames["local"] for method, frames in versions.items()}, "desired": wanted["local"]}
    return reports, panel(out / "controlled.png", boards)


def score_authors(out, root, inputs, index):
    reports, boards = {}, {}
    for key, source, edited, _, masks, _ in cohort(root):
        wanted = finish_spatial(source, edited, STRENGTH)
        versions = saved_versions(out, key, inputs[key], index)
        scores = {method: output_metrics(source, wanted,
                                         {"off": frames["unchanged"], "on": frames["authored"]}, masks)
                  for method, frames in versions.items()}
        losses = {method: [(phase, name) for phase, regions in scores["13"]["results"].items()
                           for name, row in regions.items() if passed_image({name: row}) and
                           not passed_image({name: scores[method]["results"][phase][name]})]
                  for method in ARMS}
        reports[key] = {"scores": scores, "lost_13": losses}
        boards[key] = {**{method: frames["authored"] for method, frames in versions.items()}, "desired": wanted}
    return reports, panel(out / "authored.png", boards)


def run(base, out, reverse):
    start = monotonic()
    controls()
    inputs, frozen, folders = read_inputs(base)
    out.mkdir()
    estimate = predict(inputs, out, reverse)
    json_to(out / "predictions.json", estimate)
    local, local_board = score_controls(out, inputs, estimate, frozen, folders)
    authors, author_board = score_authors(out, base, inputs, estimate)
    json_to(out / "evidence.json", {"controlled": local, "authors": authors, "control_board_sha256": local_board,
                                  "author_board_sha256": author_board,
                                  "parent_predictions_sha256": PREDICTIONS, "segmenter_sha256": CHECKPOINT_SHA,
                                  "predictions_sha256": digest(out / "predictions.json"),
                                  "protocol_sha256": digest(PROTOCOL)})
    print(f"Completed in {monotonic() - start:.2f} seconds", flush=True)


if __name__ == "__main__":
    parser = ArgumentParser(description=__doc__)
    parser.add_argument("base", type=Path)
    parser.add_argument("output", type=Path)
    parser.add_argument("--reverse", action="store_true")
    args = parser.parse_args()
    run(args.base, args.output, args.reverse)
