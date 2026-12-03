"""Render and score whole-scene holdouts for a published Lightroom batch grade."""

from argparse import ArgumentParser
from pathlib import Path

import cv2
import numpy as np
from PIL import Image
import torch

from probe_aligned_cubic_pilot import cubic_mapping, learn
from probe_lutbench_shared_look_coverage import checker, coverage, measure
from probe_portrait_published_edits import diagnose_alignment
from probe_shutter_lucas_shared_grade import AREAS, CROPS
from probe_shutter_native_registration import PDF_IMAGE, PAGE_SCALE, SIZE, STREAMS
from probe_signature_portrait_opposed_grades import passed_image
from probe_target_mirror_chroma import digest, json_to, panel, save
from probe_gros_local_editor_channel import serving
from probe_warmth_development_workbench import Case, Picture, export_cases, read_export, research13, stable
from reference_color_app.lut import apply_mapping
from spatial_render import finish_spatial


GROUPS = {"wall": ("wall",), "autumn": ("leaf-carry", "leaf-seated", "woods"),
          "indoor": ("shirt", "fireplace", "dance")}
HOLDOUTS = {"wall": ("wall", "shirt"), "shirt": ("indoor", "wall")}
PROTOCOL = Path(__file__).with_name("shutter-tonal-holdout-protocol.md")
STRENGTH = .8
SAMPLE_COUNT = 8192
RIDGE = .001


def native_xy(x, y):
    left, bottom, width, height = PDF_IMAGE
    return (round((x / PAGE_SCALE - left) / width * SIZE[0]),
            round((y / PAGE_SCALE - (720 - bottom - height)) / height * SIZE[1]))


def warp(frame, dx, dy):
    transform = np.array([[1, 0, dx], [0, 1, dy]], dtype=np.float32)
    return cv2.warpAffine(frame, transform, frame.shape[1::-1], flags=cv2.INTER_LINEAR,
                          borderMode=cv2.BORDER_REFLECT_101)[2:-2, 2:-2]


def prepare(folder, out):
    sheets = []
    for role, (_, _, sha) in zip(("before", "after"), STREAMS, strict=True):
        path = folder / "native-sheets" / f"{role}.jp2"
        if digest(path) != sha:
            raise ValueError("Changed source screenshot")
        with Image.open(path) as frame:
            sheets.append(frame.copy())
    photos, paths, detail, zones = {}, {}, {}, {}
    for name, (corner, _, (w, h)) in CROPS.items():
        x, y = corner
        origin = native_xy(x, y)
        box = (*origin, *native_xy(x+w, y+h))
        before, after = (np.array(image.crop(box)) for image in sheets)
        alignment = diagnose_alignment(before, after)
        zero = diagnose_alignment(before, before)["shift"]
        dx, dy = (a-b for a,b in zip(alignment["shift"], zero, strict=True))
        admitted = alignment["same_coordinates"] and max(abs(dx), abs(dy)) <= 1 and name != "forest"
        detail[name] = {"native_box": box, "admitted": bool(admitted), "gradient": alignment["gradient_cosine"],
                        "corrected_shift": (dx, dy)}
        if not admitted:
            continue
        photos[name] = {"before": warp(before, dx/2, dy/2), "after": warp(after, -dx/2, -dy/2)}
        paths[name] = {}
        for role, image in photos[name].items():
            p = out / f"{name}-{role}-input.png"
            paths[name][role] = Picture(p, save(p, image))
            if name in HOLDOUTS:
                expected = folder / "native-b" / f"{name}-{'source' if role == 'before' else 'author'}-aligned.png"
                if digest(expected) != paths[name][role].sha256:
                    raise ValueError("Target preparation changed from the frozen screenshot")
        zones[name] = {"whole": np.ones(photos[name]["before"].shape[:2], bool)}
        for key, (x0,y0,x1,y1) in AREAS.get(name, {}).items():
            ox, oy = origin
            a, b = native_xy(x0,y0)
            c, d = native_xy(x1,y1)
            mask = np.zeros_like(zones[name]["whole"])
            mask[b-oy-2:d-oy-2, a-ox-2:c-ox-2] = True
            zones[name][key] = mask
    return photos, paths, zones, detail


def lab(pixels):
    packed = pixels.astype(np.float32).reshape(-1, 1, 3) / 255
    return cv2.cvtColor(packed, cv2.COLOR_RGB2LAB).reshape(pixels.shape).astype(np.float64)


def design(values):
    bands = np.maximum(1 - np.abs(values[:, :1] / 25 - np.arange(5)), 0)
    features = np.column_stack((np.ones(len(values)), values[:, 1:] / 100))
    return bands, (bands[:, :, None] * features[:, None, :]).reshape(-1, 15)


def ridge(matrix, rhs):
    gram = matrix.T @ matrix
    penalty = len(matrix) * RIDGE * np.eye(matrix.shape[1])
    return np.linalg.solve(gram + penalty, matrix.T @ rhs)


def tonal_fit(source, goal):
    a, b = lab(source), lab(goal)
    weight, chroma = design(a)
    diff = b-a
    return ridge(weight, diff[:, :1]), ridge(chroma, diff[:, 1:])


def tonal_render(pixels, mapping):
    tone, chroma = mapping
    if not (np.any(tone) or np.any(chroma)):
        return pixels.copy()
    values = lab(pixels.reshape(-1,3))
    weights, features = design(values)
    adjusted = values + np.column_stack((weights @ tone, features @ chroma))
    rgb = cv2.cvtColor(adjusted.reshape(-1,1,3).astype(np.float32), cv2.COLOR_LAB2RGB)
    return np.rint(np.clip(rgb.reshape(pixels.shape),0,1)*255).astype(np.uint8)


def cubic_fit(source, goal):
    mapping = learn(source, goal, np.ones(len(source), bool))
    if mapping is None:
        raise RuntimeError("Fixed RGB cubic fit failed")
    return cubic_mapping(mapping)


def sample_groups(photos, groups, state):
    source, expected, counts = [], [], {}
    n_groups = len(groups)
    for group_index, group in enumerate(groups):
        n = SAMPLE_COUNT//n_groups + int(group_index < SAMPLE_COUNT%n_groups)
        for i, name in enumerate(group):
            count = n//len(group) + int(i < n%len(group))
            photo = photos[name]
            active = checker(photo["before"].shape)
            points = photo["before"][active]
            if len(points) < count:
                raise ValueError(f"Insufficient training pixels for {name}")
            select = np.linspace(0, len(points)-1, count, dtype=np.int64)
            source.append(points[select])
            expected.append(photo[state][active][select])
            counts[name] = count
    return np.concatenate(source), np.concatenate(expected), counts


def run(folder, out, reverse):
    cv2.setNumThreads(2)
    torch.set_num_threads(2)
    out.mkdir()
    photos, paths, zones, intake = prepare(folder, out)
    names = tuple(reversed(HOLDOUTS)) if reverse else tuple(HOLDOUTS)
    baseline_cases = {n: Case(paths[n]["before"], paths[HOLDOUTS[n][1]], {}) for n in names}
    exports = {}
    for label, factory in (("stable", stable), ("13", research13)):
        place = out / label
        place.mkdir()
        with serving(factory(place)) as api:
            exports[label] = export_cases(api, place, baseline_cases)
    json_to(out / "exports.json", exports)
    fits = {"cubic": (cubic_fit, lambda pixels, op: apply_mapping(pixels, op, 1)),
            "tonal": (tonal_fit, tonal_render)}
    result, boards = {}, {}

    for name in names:
        group, donor = HOLDOUTS[name]
        target = photos[name]["before"]
        candidates = tuple(tuple(n for n in members if n in photos) for tag, members in GROUPS.items() if tag != group)
        if not all(candidates) or any(n in GROUPS[group] for g in candidates for n in g):
            raise RuntimeError("Whole scene or its related group entered the donors")
        detail = {"held_group": group, "single": donor, "pooled_groups": candidates, "states": {}, "identity": {}}
        for label, receipt in exports.items():
            sha = receipt["targets"][name]
            test = read_export(out / label / f"identity-{sha}.png", receipt["identities"][sha], target.shape)
            detail["identity"][label] = bool(np.array_equal(test, target))
        for phase in ("before", "after"):
            rows, source_fit = {}, {}
            for label, receipt in exports.items():
                field = receipt["outputs"][name][phase]
                rows[label] = read_export(out/label/"cases"/name/f"{phase}.png", field["output"], target.shape)
            rows["half"] = finish_spatial(target, rows["13"], .5)
            for scope, inputs in (("single", ((donor,),)), ("pooled", candidates)):
                source, wanted, counts = sample_groups(photos, inputs, phase)
                if len(source) != SAMPLE_COUNT:
                    raise RuntimeError("Unequal fitting budget")
                extent, _ = coverage(source, target)
                for method, (fit, render) in fits.items():
                    label = f"{method}-{scope}"
                    model = fit(source, wanted)
                    result_frame = render(target, model)
                    rows[label] = finish_spatial(target, result_frame, STRENGTH)
                    held = {}
                    for candidate in counts:
                        base, graded = photos[candidate]["before"], photos[candidate][phase]
                        remaining = ~checker(base.shape)
                        error = np.abs(np.subtract(render(base, model)[remaining], graded[remaining], dtype=np.int16))
                        held[candidate] = {"mae": float(error.mean()), "pixel_count": int(remaining.sum())}
                    source_fit[label] = {"counts": counts, "reference_holdout": held, "coverage": extent,
                                         "reference_pass": all(v["mae"] <= 3 for v in held.values())}
            truth = finish_spatial(target, photos[name][phase], STRENGTH)
            score = {arm: {zone: measure(image, target, truth, mask) for zone, mask in zones[name].items()}
                     for arm, image in rows.items()}
            pngs = {label: save(out/f"{name}-{phase}-{label}.png", image) for label,image in rows.items()}
            detail["states"][phase] = {"scores": score, "digests": pngs, "reference_fit": source_fit,
                                       "target_answer_sha256": save(out/f"{name}-{phase}-answer.png",truth),
                                       "pass": {arm: passed_image(row) for arm,row in score.items()}}
            if phase == "after":
                boards[name] = {"target": target, "13": rows["13"], "pooled-cubic": rows["cubic-pooled"],
                                "pooled-tonal": rows["tonal-pooled"], "author-80": truth}
        result[name] = detail
    ordered = {name: result[name] for name in HOLDOUTS}
    qualified = all(all(case["identity"].values()) and
                    all(stage["pass"]["tonal-pooled"] and stage["reference_fit"]["tonal-pooled"]["reference_pass"]
                        for stage in case["states"].values()) and
                    (case["states"]["after"]["scores"]["cubic-pooled"]["whole"]["mae"] -
                     case["states"]["after"]["scores"]["tonal-pooled"]["whole"]["mae"] >= .25)
                    for case in ordered.values())
    json_to(out/"results.json", {"protocol": digest(PROTOCOL), "admission": intake, "held": ordered, "qualified": qualified,
                               "board": panel(out/"compare.png",{n: boards[n] for n in HOLDOUTS})})


if __name__ == "__main__":
    parser = ArgumentParser(description=__doc__)
    parser.add_argument("publication", type=Path)
    parser.add_argument("out", type=Path)
    parser.add_argument("--reverse", action="store_true")
    args = parser.parse_args()
    run(args.publication, args.out, args.reverse)