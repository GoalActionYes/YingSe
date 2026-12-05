"""Development probe for reference-only correction of uneven light on face skin."""

from argparse import ArgumentParser
from itertools import combinations
from pathlib import Path
from time import monotonic

import cv2
import numpy as np
import torch

from probe_face_conditioned_chroma import get_face
from probe_gros_local_editor_channel import serving
from probe_paired_style_response import REGIONS, grade, put, read_photo, transform
from probe_portrait_warmth_only import load, read_targets
from probe_reference_relative_cast import digest, encoded, json_from, linear, log_color, selected_sources
from probe_target_mirror_chroma import CHECKPOINT, json_to, panel
from probe_warmth_development_workbench import Case, Picture, export_cases
from reference_color_app.server import make_server
from segment import Segmenter
from spatial_workbench import make_spatial_workbench
from verify_clemons_frontal_warmth import BOUNDS, crop, project_color


YUNET_SHA = "8f2383e4dd3cfbb4553ea8718107fc0423210dc964f9f4280604804ed2552fa4"
NO_FACE_SHA = "b0ac2b7c442f08a96833166908e7dfaf8545e4751223684c6ed5b124467e2ee8"
LUMA = np.array([.2126, .7152, .0722])
PROTOCOL = Path(__file__).with_name("bilateral-face-light-protocol.md")
ARMS = ("stable", "baseline", "half", "bilateral")
GROS_ZONES = ("cheek_left", "cheek_right", "screen_left", "screen_right")


def landmarks(detector, photo):
    height, width = photo.shape[:2]
    scale = min(1., 512 / max(height, width))
    view = cv2.resize(photo, (round(width * scale), round(height * scale)), interpolation=cv2.INTER_AREA)
    detector.setInputSize(view.shape[1::-1])
    _, boxes = detector.detect(cv2.cvtColor(view, cv2.COLOR_RGB2BGR))
    if boxes is None or len(boxes) != 1 or boxes[0, -1] < .85:
        return None
    points = boxes[0, 4:14].reshape(5, 2) / scale
    eyes = points[:2][np.argsort(points[:2, 0])]
    mouth = points[3:][np.argsort(points[3:, 0])]
    center = eyes.mean(axis=0)
    distance = float(np.linalg.norm(eyes[1] - eyes[0]))
    if distance < 24:
        return None
    horizontal = (eyes[1] - eyes[0]) / distance
    vertical = np.array([-horizontal[1], horizontal[0]])
    if abs(float((points[2] - center) @ horizontal)) > .24 * distance:
        return None
    return center, horizontal, vertical, distance, eyes * .45 + mouth * .55


def smooth(values):
    t = np.clip(values, 0., 1.)
    return t * t * (3. - 2. * t)


def correct(reference, face, skin):
    if face is None:
        return reference, {"route": "no_landmarks"}
    center, horizontal, vertical, distance, cheeks = face
    height, width = reference.shape[:2]
    y, x = np.ogrid[:height, :width]
    data = linear(reference)
    luma = data @ LUMA
    valid = (skin >= 1.) & np.all((reference >= 16) & (reference <= 239), axis=-1)
    support, brightness, colors = [], [], []
    for xpos, ypos in cheeks:
        dx, dy = x - xpos, y - ypos
        u = (dx * horizontal[0] + dy * horizontal[1]) / (.14 * distance)
        v = (dx * vertical[0] + dy * vertical[1]) / (.18 * distance)
        region = valid & (u*u + v*v <= 1.)
        support.append(int(region.sum()))
        if support[-1]:
            brightness.append(float(np.median(luma[region])))
            colors.append(np.median(log_color(data[region]), axis=0))
    report = {"support": support, "landmark_cheeks": cheeks.round(2).tolist()}
    if min(support) < 128:
        return reference, dict(report, route="support")
    bright = int(brightness[1] > brightness[0])
    ratio = brightness[bright] / brightness[1 - bright]
    delta = colors[bright] - colors[1 - bright]
    report.update(bright_side=bright, luma_ratio=ratio, delta=delta.tolist())
    if ratio < 1.25 or np.linalg.norm(delta) < .06:
        return reference, dict(report, route="balanced")

    u = ((x - center[0]) * horizontal[0] + (y - center[1]) * horizontal[1]) / distance
    side = (2 * bright - 1) * u
    weight = smooth(side / .25) * skin
    correction = np.clip(delta, -.30, .30)
    gain = np.exp(-weight[..., None] * np.array([correction[0], 0., correction[1]]))
    proposal = data * gain
    proposal *= np.divide(luma, proposal @ LUMA, out=np.ones_like(luma), where=luma > 0)[..., None]
    peak = proposal.max(axis=-1)
    proposal /= np.maximum(peak, 1.)[..., None]
    candidate = encoded(proposal)
    candidate[weight == 0] = reference[weight == 0]
    changed = np.any(candidate != reference, axis=-1)
    return candidate, dict(report, route="corrected", pixels=int(changed.sum()),
                           clipped=int(((peak > 1.) & (weight > 0)).sum()))


def groups(base):
    inputs = selected_sources(base)
    for family, views in inputs.items():
        target = "linus" if family == "gros3" else "gros"
        for capture, paths in views.items():
            images = {role: read_photo(*record) for role, record in paths.items()}
            warm = .10 if family.startswith("gros") else -np.log(.907896471825135)
            if "on" not in images:
                images["on"] = transform(images["off"], (warm, 0.))
            yield family, capture, target, images, (warm, 0.)


def metrics(pairs, original, expected, zone, name, bounds, authored):
    target = crop(original.astype(np.int32), name, zone, bounds)
    wanted = project_color(crop(expected.astype(np.int32), name, zone, bounds) - target)
    strength = float(np.vdot(wanted, wanted))
    reference = []
    stats = {}
    face = zone.startswith("cheek")
    for capture, (ungraded, graded) in pairs.items():
        off, on = (crop(image.astype(np.int32), name, zone, bounds) for image in (ungraded, graded))
        reference.append(off)
        response = project_color(on - off)
        ratio = float(np.vdot(wanted, response) / strength) if strength and not authored else None
        measured = float(np.abs(response - wanted).mean()) if not authored else None
        drift = float(np.abs(off - target).mean())
        spread = (on - off)[..., 0] - (on - off)[..., 2]
        style_ok = not face or authored or (ratio is not None and .75 <= ratio <= 1.25 and measured <= 3)
        stats[capture] = dict(off_mae=drift, style_mae=measured, style_ratio=ratio, style_pass=style_ok,
                              red_minus_blue=float(np.median(spread)))
    spread = max((float(np.abs(project_color(a - b)).mean()) for a, b in combinations(reference, 2)), default=0.)
    passed = not authored and spread <= 3. and all(row["off_mae"] <= 3 and row["style_pass"] for row in stats.values())
    return dict(captures=stats, capture_spread=spread, passed=passed)


def run(base, model, out, reverse):
    start = monotonic()
    if digest(model) != YUNET_SHA:
        raise ValueError("Changed YuNet model")
    detector = cv2.FaceDetectorYN.create("onnx", model.read_bytes(), b"", (320, 320), .75, .3, 100)
    torch.set_num_threads(4)
    cv2.setNumThreads(2)
    out.mkdir(parents=True)
    target_records, _ = read_targets(base)
    targets = {name: load(base, out, record) for name, record in target_records.items()}
    scene_source = read_photo(base / "warmer-author-choice-final-a/inputs/warm-edit.png", NO_FACE_SHA)
    targets["scene"] = scene_source
    cases = list(groups(base))
    cases.extend((("same", "identity", "gros", {"off": targets["gros"]}, (0., 0.)),
                  ("no-reference-face", "scene", "gros", {"off": scene_source}, (0., 0.)),
                  ("no-target-face", "scene", "scene", {"off": cases[0][3]["off"]}, (0., 0.))))
    if reverse:
        cases.reverse()
    figures = {name: Picture(out / "targets" / f"{name}.png", put(out / "targets" / f"{name}.png", image))
               for name, image in targets.items()}
    target_faces = {name: landmarks(detector, photo) is not None for name, photo in targets.items()}
    if target_faces["scene"]:
        raise AssertionError("Declared no-face scene detected as a face")
    segmenter = Segmenter()
    recipes, changes, bindings = {}, {}, {}
    try:
        for family, capture, target, refs, warm in cases:
            key = f"{family}/{capture}"
            variants = {}
            changes[key] = {}
            recipes[key] = (target, warm, tuple(refs))
            for role, reference in refs.items():
                path = out / "references" / key / f"{role}.png"
                variants[role] = Picture(path, put(path, reference))
                if family == "same" or not target_faces[target]:
                    adjusted, detail = reference, {"route": "same" if family == "same" else "no_target_face"}
                else:
                    points = landmarks(detector, reference)
                    skin = get_face(segmenter, reference)[0] if points is not None else None
                    adjusted, detail = correct(reference, points, skin)
                new = out / "references" / key / f"{role}-bilateral.png"
                variants[f"{role}-bilateral"] = Picture(new, put(new, adjusted))
                changes[key][role] = detail
            bindings[key] = Case(figures[target], variants, {})
    finally:
        segmenter.close()
    json_to(out / "reference-readouts.json", changes)

    normal = {key: Case(value.target, {r: p for r, p in value.references.items() if "-" not in r}, {})
              for key, value in bindings.items()}
    workbench = make_spatial_workbench(out / "13/session", enhanced=True)
    if workbench.store.engine.checkpoint_sha != CHECKPOINT:
        raise ValueError("Wrong frozen 13 checkpoint")
    with serving(workbench) as url:
        current = export_cases(url, out / "13", bindings)
    with serving(make_server(out / "stable/session")) as url:
        stable = export_cases(url, out / "stable", normal)

    json_to(out / "exports.json", {"13": current, "stable": stable})
    score(out, current, stable, recipes, targets, changes, target_faces)
    if monotonic() - start > 360:
        raise TimeoutError("Exceeded preregistered machine budget")


def saved_output(out, variant, receipt, key, role):
    path = out / variant / "cases" / key / f"{role}.png"
    return read_photo(path, receipt["outputs"][key][role]["output"])


def score(out, current, stable, recipes, targets, changes, target_faces):
    bounds = json_from(BOUNDS, REGIONS)
    measurements, unchanged = {}, {}
    for key, (name, warm, roles) in sorted(recipes.items()):
        family, capture = key.split("/")
        target = targets[name]
        images = {arm: [] for arm in ARMS}
        for role in roles:
            old = saved_output(out, "13", current, key, role)
            images["baseline"].append(old)
            images["bilateral"].append(saved_output(out, "13", current, key, f"{role}-bilateral"))
            images["stable"].append(saved_output(out, "stable", stable, key, role))
            images["half"].append(np.rint((target.astype(np.int16) + old) / 2).astype(np.uint8))
        if len(roles) == 1:
            same = bool(np.array_equal(images["baseline"][0], images["bilateral"][0]))
            if not same or family == "same" and not np.array_equal(images["bilateral"][0], target):
                raise AssertionError(f"Negative regression: {key}")
            unchanged[family] = same
            continue
        row = measurements.setdefault(family, {"name": name, "warm": warm, "arms": {a: {} for a in ARMS}})
        for arm, pair in images.items():
            row["arms"][arm][capture] = pair
        rows = {role: {"target": target, **{arm: images[arm][index] for arm in ARMS}}
                for index, role in enumerate(roles)}
        panel(out / f"{family}-{capture}-compare.png", rows)

    results = {}
    for family, row in measurements.items():
        name = row["name"]
        zones = GROS_ZONES if name == "gros" else ("cheek",)
        target = targets[name]
        expected = grade(target, row["warm"])
        results[family] = {arm: {zone: metrics(pairs, target, expected, zone, name, bounds, family == "mairi")
                                  for zone in zones} for arm, pairs in row["arms"].items()}
    report = dict(results=results, negatives=unchanged, target_face=target_faces, readouts=changes,
                  checkpoint=CHECKPOINT, detector=YUNET_SHA, opencv=cv2.__version__, protocol=digest(PROTOCOL),
                  code=digest(Path(__file__)), exports=digest(out / "exports.json"))
    json_to(out / "results.json", report)
    corrected = sum(r["route"] == "corrected" for item in changes.values() for r in item.values())
    print(f"Corrected {corrected} references; evaluated {len(results)} groups", flush=True)


if __name__ == "__main__":
    parser = ArgumentParser(description=__doc__)
    parser.add_argument("base", type=Path)
    parser.add_argument("model", type=Path)
    parser.add_argument("out", type=Path)
    parser.add_argument("--reverse", action="store_true")
    args = parser.parse_args()
    run(args.base.resolve(), args.model.resolve(), args.out.resolve(), args.reverse)
