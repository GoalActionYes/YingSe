"""Compare one or two reference-derived chroma offsets on ordinary photo pairs."""

from argparse import ArgumentParser
from pathlib import Path
from time import monotonic

import numpy as np
import torch

from background_intervention import LUMA, edit_weight, target_regions
from person_segmenter import CHECKPOINT_SHA, PersonSegmenter
from probe_authored_portrait_axis_limits import GOLD, REPID, checked_record, cohort, read_state
from probe_authored_reference_original_axes import originals
from probe_canon_authored_cross_scene import reference_pairs
from probe_colour_density_ratio import evaluate
from probe_gray_edge_correction import PARENT_SHA
from probe_local_chroma_redistribution import PARENT_REPORT
from probe_local_edit_toggle import ROLES, compare, gates_for, mask_for
from probe_reference_chroma_spread import PARENT, ROOT
from probe_target_mirror_chroma import checked_json, checked_rgb, digest, json_to, panel, save
from probe_warmth_development_workbench import STRENGTH
from spatial_render import finish_spatial


METHODS = ("pooled", "regional")
PHASES = ("unchanged", "authored")


def describe(image, weights):
    light = image @ LUMA
    colors = image - light[..., None]
    low_chroma = np.ptp(image, axis=-1) <= 48
    result = {}
    for edge in range(40, 232, 32):
        valid = low_chroma & (light >= edge) & (light < edge + 32) & weights
        count = int(valid.sum())
        if count >= 32:
            result[edge] = (count, np.median(colors[valid], axis=0))
    return result


def estimate(target, reference):
    shared = sorted(target.keys() & reference.keys())
    if len(shared) < 2:
        return None, shared
    weights = [min(target[band][0], reference[band][0]) for band in shared]
    shift = np.average([reference[band][1] - target[band][1] for band in shared], axis=0, weights=weights)
    shift -= shift @ LUMA
    peak = np.abs(shift).max()
    return shift / max(1., peak / 24.), shared


def reconstruct(image, baseline, proposed):
    color = image - (image @ LUMA)[..., None] + STRENGTH * proposed
    light = (baseline @ LUMA)[..., None]
    room = np.where(color > 0, 255 - light, light)
    ratio = np.divide(room, np.abs(color), out=np.full_like(color, np.inf), where=color != 0)
    projected = light + color * np.minimum(1., ratio.min(axis=-1, keepdims=True))
    return np.rint(projected.clip(0, 255)).astype(np.uint8)


class Matcher:
    def __init__(self):
        path = ROOT / ".tools/torch-cache/segmentation/deeplabv3_mobilenet_v3_large-fc3c493d.pth"
        if not path.is_file() or digest(path) != CHECKPOINT_SHA:
            raise ValueError("Expected the frozen local segmentation weights")
        self.segmenter = PersonSegmenter("cuda")
        self.cache = {}

    def observations(self, image):
        key = (image.shape, image.tobytes())
        if key not in self.cache:
            person, _ = self.segmenter.predict(image)
            masks = {"person": person >= .8, "setting": person <= .2,
                     "pooled": np.ones(person.shape, dtype=bool)}
            self.cache[key] = (person, {name: describe(image, mask) for name, mask in masks.items()})
        return self.cache[key]

    def grade(self, image, reference, baseline):
        if np.array_equal(image, reference):
            return {name: image.copy() for name in METHODS}, {"route": "identity"}
        person, target = self.observations(image)
        _, source = self.observations(reference)
        shifts = {name: estimate(parts, source[name]) for name, parts in target.items()}
        pooled = shifts["pooled"][0]
        details = {name: {"shift": shift.tolist() if shift is not None else None, "bins": support}
                   for name, (shift, support) in shifts.items()}
        if pooled is None:
            return {name: baseline.copy() for name in METHODS}, {"route": "baseline", "estimates": details}
        global_grade = reconstruct(image, baseline, pooled)
        human, setting = shifts["person"][0], shifts["setting"][0]
        if human is None or setting is None:
            return {"pooled": global_grade, "regional": global_grade}, {"route": "pooled", "estimates": details}
        mixed = human * person[..., None] + setting * (1 - person[..., None])
        return {"pooled": global_grade, "regional": reconstruct(image, baseline, mixed)}, {
            "route": "regional", "estimates": details, "person_pixels": int((person >= .8).sum()),
        }


def author_baselines(base):
    gold = checked_record(base, "gold_exports")
    repid = checked_record(base, "repid_exports")["workbenches"]
    result = {}
    for target, donor in (("home", "statue"), ("statue", "home")):
        result[f"gold-{target}"] = {phase: read_state(base / GOLD, target, f"{donor}-{role}", gold)
                                    for phase, role in zip(PHASES, ("off", "on"), strict=True)}
    for target in ("0804", "1831"):
        result[f"repid-{target}"] = {phase: read_state(base / REPID, target, role, repid)
                                     for phase, role in zip(PHASES, ("original", "plus25"), strict=True)}
    return result


def prediction(probe, out, name, target, refs, originals):
    report = {}
    for role, reference in refs.items():
        frames, details = probe.grade(target, reference, originals[role])
        report[role] = {"analysis": details, "outputs": {
            arm: save(out / f"{name}-{role}-{arm}.png", frame) for arm, frame in frames.items()
        }}
    identity, stats = probe.grade(target, target, 255 - target)
    assert stats["route"] == "identity"
    for value in identity.values():
        np.testing.assert_array_equal(value, target)
    return report


def outputs(out, predictions, name, arm, roles):
    return {role: checked_rgb(out / f"{name}-{role}-{arm}.png", predictions[name][role]["outputs"][arm])
            for role in roles}


def controlled(out, predictions, frozen, parent, baselines, targets, folders):
    rows, boards = {}, {}
    for name, record in sorted(frozen.items()):
        target = targets[name]
        human, reference_human = (mask_for(parent[name], ident) for ident in name.split("-"))
        weights = tuple(edit_weight(mask, 1)[0] if mask.any() else np.zeros(mask.shape)
                        for mask in (human, reference_human))
        areas = target_regions(target, human)
        areas.update(edited_core=weights[0] == 1, untouched=weights[0] == 0,
                     neutral_person=human & areas["neutral_proxy"],
                     neutral_edited=(weights[0] == 1) & areas["neutral_proxy"])
        expected = {role: checked_rgb(folders[name] / f"{role}-expected.png", record["files"][f"{role}-expected.png"])
                    for role in ROLES}
        versions = {"13": baselines[name], **{arm: outputs(out, predictions, name, arm, ROLES) for arm in METHODS}}
        rows[name] = {}
        for arm, frames in versions.items():
            values = compare(frames, expected, areas)
            rows[name][arm] = {"metrics": values, "gates": gates_for(values, frames, (human, reference_human), weights)}
        for role in ("local", "whole"):
            boards[f"{name} {role}"] = {"target": target, **{arm: frames[role] for arm, frames in versions.items()},
                                      "desired": expected[role]}
    return rows, boards


def run(base, out, reverse):
    start = monotonic()
    torch.set_num_threads(4)
    torch.backends.cuda.matmul.allow_tf32 = False
    torch.backends.cudnn.allow_tf32 = False
    out.mkdir()
    frozen = checked_json(ROOT / "docs/research/2026-11-18-local-edit-toggle-evidence.json", PARENT_REPORT)["cases"]
    parent = {item["pair"]: item for item in checked_json(PARENT / "results.json", PARENT_SHA)["cases"]}
    folders = {name: base / "local-edit-toggle-v1" / name for name in frozen}
    probe = Matcher()
    predictions, baselines, targets = {}, {}, {}
    for name in sorted(frozen, reverse=reverse):
        files = frozen[name]["files"]
        folder = folders[name]
        targets[name] = checked_rgb(folder / "target.png", files["target.png"])
        refs = {role: checked_rgb(folder / f"{role}-reference.png", files[f"{role}-reference.png"]) for role in ROLES}
        baselines[name] = {role: checked_rgb(folder / f"{role}-current13.png", files[f"{role}-current13.png"])
                           for role in ROLES}
        predictions[name] = prediction(probe, out, name, targets[name], refs, baselines[name])
    photos, refs, authors = originals(base), dict(reference_pairs(base)), author_baselines(base)
    for name in sorted(photos, reverse=reverse):
        predictions[name] = prediction(probe, out, name, photos[name], refs[name], authors[name])
    json_to(out / "predictions.json", predictions)
    controls, sheets = controlled(out, predictions, frozen, parent, baselines, targets, folders)
    results, boards = {}, {}
    for name, original, edited, baseline, masks, _ in cohort(base):
        expected = finish_spatial(original, edited, STRENGTH)
        versions = {"13": baseline, **{arm: outputs(out, predictions, name, arm, PHASES) for arm in METHODS}}
        results[name] = {arm: evaluate(name, original, expected, frames, masks) for arm, frames in versions.items()}
        for role in PHASES:
            boards[f"{name} {role}"] = {"reference": refs[name][role],
                                       **{arm: frames[role] for arm, frames in versions.items()},
                                       "desired": original if role == "unchanged" else expected}
    json_to(out / "evidence.json", {"controlled": controls, "authors": results, "segmentation_sha256": CHECKPOINT_SHA,
                                   "controlled_board": panel(out / "controlled.png", sheets),
                                   "authors_board": panel(out / "authors.png", boards)})
    print(f"Done in {monotonic() - start:.2f} seconds", flush=True)


if __name__ == "__main__":
    parser = ArgumentParser(description=__doc__)
    parser.add_argument("base", type=Path)
    parser.add_argument("output", type=Path)
    parser.add_argument("--reverse", action="store_true")
    args = parser.parse_args()
    run(args.base, args.output, args.reverse)
