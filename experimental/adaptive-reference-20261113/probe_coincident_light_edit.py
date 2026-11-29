"""Create and replay a controlled warmth edit at the site of a real lamp change."""

from argparse import ArgumentParser
from pathlib import Path

import cv2
import numpy as np
import torch

from probe_gros_local_editor_channel import actual_png, request, serving
from probe_matched_wall_warmth_workbench import SOURCE, TARGETS, load, scores, target_areas
from probe_paired_wall_warmth_coordinate import lab, replay
from probe_reference_warmth_localization import AXIS, chroma_maps, load_conditions, overlap, proposal, thumbnail
from probe_shared_authored_tone_admission import support
from probe_target_mirror_chroma import CHECKPOINT, STRENGTH, checked_json, checked_rgb, digest, json_to, panel, save
from spatial_render import finish_spatial
from spatial_workbench import make_spatial_workbench


CASES = {
    "wall/mit": ("cold", "warm"),
    "wall/beyond_rgb": ("cold", "warm"),
    "fau/lion_w_b-w_r": ("w_b", "w_r"),
    "fau/bmug_w_b-w_r": ("w_b", "w_r"),
}


def magnitude(vector):
    return float(np.linalg.norm(vector))


def cosine(a, b):
    norms = magnitude(a) * magnitude(b)
    return float(np.dot(a, b) / norms) if norms else None


def lamp_footprint(chroma_delta):
    return proposal(*chroma_maps(chroma_delta)["multiscale"])


def author_edit(original, lit, footprint):
    original_small, lit_small = map(thumbnail, (original, lit))
    valid = footprint & support(original_small) & support(lit_small)
    if not valid.any():
        return original.copy(), np.zeros(3), np.zeros(original.shape[:2], np.float32)
    local_delta = lab(lit_small[valid]) - lab(original_small[valid])
    direction = np.r_[0., np.median(local_delta[:, 1:], axis=0)]
    distance = cv2.distanceTransform((~footprint).astype(np.uint8), cv2.DIST_L2,
                                     cv2.DIST_MASK_PRECISE)
    weight = np.clip(1 - distance / 3, 0, 1)
    height, width = original.shape[:2]
    weight = cv2.resize(weight, (width, height), interpolation=cv2.INTER_LINEAR)
    return replay(original, weight, direction, "lab_d50"), direction, weight


def qualify(original, lit, edited, footprint, physical):
    original_small, lit_small, edited_small = map(thumbnail, (original, lit, edited))
    first, second, third = map(lab, (original_small, lit_small, edited_small))
    actual = second - first
    applied = third - first
    rendered_footprint, rendered = lamp_footprint(applied[:, :, 1:])
    jointly_valid = footprint & support(original_small) & support(lit_small) & support(edited_small)
    area = int(footprint.sum())
    coverage = float(jointly_valid.sum() / area) if area else 0.
    iou = overlap(footprint, rendered_footprint)
    same_place = bool(rendered_footprint[tuple(physical["point"])] and footprint[tuple(rendered["point"])])
    result = {"pixels": area, "coverage": coverage, "iou": iou, "same_place": same_place,
              "physical_peak": physical, "edited_peak": rendered, "passed": False}
    if jointly_valid.any():
        real_delta = np.median(actual[jointly_valid], axis=0)
        edit_delta = np.median(applied[jointly_valid], axis=0)
        real_chroma, edit_chroma = real_delta[1:], edit_delta[1:]
        r, e = magnitude(real_chroma), magnitude(edit_chroma)
        angle = cosine(real_chroma, edit_chroma)
        ratio = e / r if r else None
        passed = (physical["accepted"] and rendered["accepted"] and same_place and iou >= .30
                  and area >= 24 and coverage >= .8 and min(r, e) >= 3 and angle >= .90
                  and .75 <= ratio <= 1.25 and real_chroma @ AXIS > 0)
        result.update(physical_lab=real_delta.tolist(), edited_lab=edit_delta.tolist(),
                      physical_chroma=r, edited_chroma=e, cosine=angle, ratio=ratio,
                      luma_abs_p95_both=[float(np.quantile(np.abs(delta[:, :, 0][jointly_valid]), .95))
                                         for delta in (actual, applied)],
                      passed=bool(passed))
    diff = np.abs(lit_small.astype(np.int16) - edited_small)
    result["reference_rgb8_mae"] = float(diff.mean())
    result["reference_outside_lamp_rgb8_mae"] = float(diff[~footprint].mean())
    return result


def prepare(base, out):
    sources = load_conditions(base)
    records = {}
    for case, (first, second) in CASES.items():
        original, lit = [sources[case][name][0] for name in (first, second)]
        first_lab, second_lab = (lab(thumbnail(image)) for image in (original, lit))
        footprint, physical = lamp_footprint(second_lab[:, :, 1:] - first_lab[:, :, 1:])
        edited, direction, weight = author_edit(original, lit, footprint)
        folder = out / case
        folder.mkdir(parents=True)
        frames = dict(base=original, captured=lit, edited=edited)
        hashes = {role: save(folder / f"{role}.png", image) for role, image in frames.items()}
        frames = {role: checked_rgb(folder / f"{role}.png", identity) for role, identity in hashes.items()}
        if any(not np.array_equal(before, frames[role]) for role, before in
               (("base", original), ("captured", lit), ("edited", edited))):
            raise ValueError("Saved reference changed pixels")
        if not np.array_equal(original[weight == 0], edited[weight == 0]):
            raise ValueError("Applied warmth changed pixels outside the feather")
        row = qualify(footprint=footprint, physical=physical, original=frames["base"],
                      lit=frames["captured"], edited=frames["edited"])
        row.update(hashes=hashes, lamps=[first, second], requested_lab=direction.tolist(),
                   mask=save(folder / "lamp-footprint.png", footprint.astype(np.uint8)*255),
                   edit_area=float((weight > 0).mean()),
                   board=panel(folder / "reference.png", {"reference": frames}))
        records[case] = row
        print(case, row["passed"], {field: row.get(field) for field in ("iou", "cosine", "coverage", "ratio")}, flush=True)
    return records


def source_targets(base):
    root = base / "shared-local-warmth-v2"
    all_scenes = checked_json(root / "results.json", SOURCE)["results"]
    targets = {}
    for family, name, level in TARGETS:
        scene = all_scenes[family][name]
        scene["folder"] = root / family / name
        if not scene["frames"][level]["metrics"]["admitted"]:
            raise ValueError("Changed frozen target set")
        path, original = load(scene, f"{level}-off")
        targets[f"{family}-{name}"] = (family, level, scene, path, original)
    return targets


def export(server, out, references, targets):
    target_ids = {target: request(server, "/api/media", row[3].read_bytes(), "image.png")["id"]
                  for target, row in targets.items()}
    receipt = {}
    for case, ref in references.items():
        folder = out / case
        ids = {role: request(server, "/api/media", (folder / f"{role}.png").read_bytes(), "image.png")["id"]
               for role in ref["hashes"]}
        grades = receipt[case] = {}
        for target, tid in target_ids.items():
            destination = folder / target
            destination.mkdir()
            grades[target] = {role: actual_png(server, tid, rid, destination / f"{role}.png")[1]
                              for role, rid in {**ids, "identical": tid}.items()}
    return receipt


def score_target(folder, target, hashes, references):
    family, level, scene, _, original = target
    portrait = family == "gros"
    expected = original if portrait else finish_spatial(original, load(scene, f"{level}-on")[1], STRENGTH)
    areas = target_areas(original, scene, portrait)
    outputs = {role: checked_rgb(folder / f"{role}.png", identity) for role, identity in hashes.items()}
    if any(value.shape != original.shape for value in outputs.values()):
        raise ValueError("Export dimensions changed")
    exact = bool(np.array_equal(original, outputs.pop("identical")))
    measured = scores(original, expected, outputs, areas)
    for region, mask in areas.items():
        row = measured[region]
        if portrait:
            compared = float(np.abs(outputs["captured"][mask].astype(np.int16) - original[mask]).mean())
            row["captured_matches_original_mae"] = compared
            row["joint_passed"] = row["joint_passed"] and compared <= 3
        base = outputs["base"][mask].astype(np.int16)
        changes = [outputs[role][mask] - base for role in ("captured", "edited")]
        change_maes = [float(np.abs(value).mean()) for value in changes]
        vectors = [value.mean(axis=0) for value in changes]
        angle = cosine(*vectors)
        row.update(change_maes=change_maes, vectors_rgb8=[value.tolist() for value in vectors],
                   sensitivity_cosine=angle, same_direction=bool(angle is not None and angle >= .90
                                                                 and min(change_maes) >= 1))
    comparison = panel(folder / "comparison.png", {"target": dict(original=original, expected=expected),
                       "reference": references, "workbench": outputs})
    return dict(identical=exact, passed=exact and all(row["joint_passed"] for row in measured.values()),
                regions=measured, board=comparison)


def run(base, out):
    torch.set_num_threads(4)
    cv2.setNumThreads(1)
    if STRENGTH != .8:
        raise ValueError("Unexpected grading strength")
    protocol = Path(__file__).with_name("coincident-light-edit-protocol.md")
    out.mkdir()
    gathered = prepare(base, out)
    json_to(out / "qualification.json", gathered)
    refs = {name: evidence for name, evidence in gathered.items() if evidence["passed"]}
    results = dict(protocol=digest(protocol), script=digest(Path(__file__)), strength=STRENGTH,
                   checkpoint=CHECKPOINT, source=SOURCE, qualification=digest(out / "qualification.json"),
                   references=gathered, workbench={})
    if refs:
        targets = source_targets(base)
        with serving(make_spatial_workbench(out / "session", enhanced=True)) as server:
            if server.store.engine.checkpoint_sha != CHECKPOINT:
                raise ValueError("Unexpected workbench model identity")
            receipt = export(server, out, refs, targets)
        json_to(out / "exports.json", receipt)
        results["receipt"] = digest(out / "exports.json")
        for case, grades in receipt.items():
            folder = out / case
            reference_images = {role: checked_rgb(folder / f"{role}.png", identity)
                                for role, identity in refs[case]["hashes"].items()}
            results["workbench"][case] = {target: score_target(folder / target, targets[target], hashes, reference_images)
                                          for target, hashes in grades.items()}
    json_to(out / "results.json", results)
    print(f"{len(refs)}/{len(gathered)} matched lamp/edit controls; "
          f"{sum(len(rows) for rows in results['workbench'].values())} target comparisons", flush=True)


if __name__ == "__main__":
    parser = ArgumentParser(description=__doc__)
    parser.add_argument("base", type=Path)
    parser.add_argument("out", type=Path)
    run(**vars(parser.parse_args()))
