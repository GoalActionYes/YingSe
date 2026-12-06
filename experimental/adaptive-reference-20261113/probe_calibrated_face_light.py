"""Compare a cross-person calibrated light response against an uncorrected gain."""

from argparse import ArgumentParser
from pathlib import Path
from time import monotonic

import cv2
import numpy as np
from PIL import Image
import torch

from probe_authored_portrait_axis_limits import cohort
from probe_authored_reference_original_axes import originals
from probe_bilateral_face_light import YUNET_SHA
from probe_canon_authored_cross_scene import reference_pairs
from probe_darktable_info_balance import output_metrics
from probe_lightstage_two_input import PARENT, STRENGTH, TAGS, render
from probe_reference_relative_cast import linear, encoded
from segment import LABELS, SHA256 as SEGMENT_SHA, Segmenter
from probe_signature_portrait_opposed_grades import measure, passed_image
from probe_target_mirror_chroma import checked_json, checked_rgb, digest, json_to, panel, save
from spatial_render import SpatialEngine, finish_spatial


PROTOCOL = Path(__file__).with_name("calibrated-face-light-protocol.md")
ARMS = ("13", "mean", "calibrated")
TARGETS = ("gold-home", "repid-1831")
CAPTURE = "lightstage-face-development-20261206-a4"


def cheek_means(detector, pixels):
    h, w = pixels.shape[:2]
    scale = 360. / max(h, w)
    image = cv2.resize(pixels, (round(w * scale), round(h * scale)),
                       interpolation=cv2.INTER_AREA if scale < 1 else cv2.INTER_LINEAR)
    detector.setInputSize(image.shape[1::-1])
    _, faces = detector.detect(cv2.cvtColor(image, cv2.COLOR_RGB2BGR))
    if faces is None or len(faces) != 1 or faces[0, -1] < .85:
        return None
    points = faces[0, 4:14].reshape(5, 2)
    eyes = points[:2][np.argsort(points[:2, 0])]
    mouth = points[3:][np.argsort(points[3:, 0])]
    axis = eyes[1] - eyes[0]
    width = np.linalg.norm(axis)
    if width < 20:
        return None
    u = axis / width
    v = np.array([-u[1], u[0]])
    centers = eyes * .46 + mouth * .54
    y, x = np.ogrid[:image.shape[0], :image.shape[1]]
    valid = np.all((image >= 16) & (image <= 239), axis=-1)
    colors = np.log(np.maximum(linear(image), 1e-9))
    rows = []
    for cx, cy in centers:
        dx, dy = x-cx, y-cy
        span = ((dx*u[0]+dy*u[1])/(.21*width))**2 + ((dx*v[0]+dy*v[1])/(.24*width))**2
        sample = colors[(span <= 1.) & valid]
        if len(sample) < 48:
            return None
        rows.append(np.median(sample, axis=0))
    return np.stack(rows)


def skin_means(segmenter, image):
    scores, receipt = segmenter.predict(image)
    assert receipt["model_sha256"] == SEGMENT_SHA
    skin = (scores[..., LABELS.index("face_skin")] >= .70) & np.all((image >= 16) & (image <= 239), axis=-1)
    xs = np.nonzero(skin)[1]
    if not xs.size:
        return None
    x = np.arange(image.shape[1])
    pivot = np.median(xs)
    halves = (skin & (x < pivot), skin & (x >= pivot))
    if min(mask.sum() for mask in halves) < 48:
        return None
    values = np.log(np.maximum(linear(image), 1e-9))
    return np.stack([np.median(values[mask], axis=0) for mask in halves])


def contrast(cheeks):
    side = cheeks[0] - cheeks[1]
    return side[[0, 2]] - side[1]


def calibration(describe, references):
    white, a, b = (describe(references[tag]) for tag in ("white", "light-a", "light-b"))
    if any(row is None for row in (white, a, b)):
        return None
    shift = (b-a)*.5
    axis = contrast(shift)
    if np.linalg.norm(axis) < .04:
        return None
    return np.stack((contrast(white), axis)), shift.mean(axis=0)


def predict(target, reference, engine, describe, trained):
    baseline = render(engine, target, reference, STRENGTH)
    a, b = describe(target), describe(reference)
    if np.array_equal(target, reference) or a is None or b is None:
        return dict.fromkeys(ARMS, baseline), {"route": "baseline"}
    delta = (b-a).mean(axis=0)

    def apply(shift):
        limit = np.log(1.4)
        values = encoded(linear(target)*np.exp(np.clip(shift, -limit, limit)))
        return finish_spatial(target, values, STRENGTH)

    raw = apply(delta)
    if trained is None or np.linalg.norm(trained[0][1]) < .04:
        return {"13": baseline, "mean": raw, "calibrated": baseline}, {"route": "no_calibration"}
    (center, axis), average = trained
    amount = float(np.clip(((contrast(b)-center) @ axis) / (axis @ axis), -1.5, 1.5))
    gain = delta - amount*average
    return {"13": baseline, "mean": raw, "calibrated": apply(gain)}, {
        "route": "calibrated", "coefficient": amount, "raw_gain_ln": delta.tolist(), "calibrated_gain_ln": gain.tolist()}


def run(base, out, reverse, skin_halves):
    start = monotonic()
    out.mkdir()
    cv2.setNumThreads(2)
    torch.set_num_threads(2)
    model = base / "yunet-cheek-landmarks-v1/face_detection_yunet_2023mar.onnx"
    assert digest(model) == YUNET_SHA
    detector = cv2.FaceDetectorYN.create("onnx", model.read_bytes(), b"", (320, 320), .75, .3, 100)
    engine = SpatialEngine("multiref-v1")
    segmenter = Segmenter() if skin_halves else None
    cache = {}

    def describe(image):
        key = (image.shape, image.tobytes())
        if key not in cache:
            cache[key] = skin_means(segmenter, image) if skin_halves else cheek_means(detector, image)
        return cache[key]

    folder = base / CAPTURE
    archive = checked_json(folder / "evidence.json", PARENT)
    basis_inputs = {who: {tag: checked_rgb(folder / f"{who}-{tag}.png", entry["output_png"][tag])
                          for tag in TAGS} for who, entry in archive.items()}
    priors = {who: calibration(describe, photos) for who, photos in basis_inputs.items()}
    valid = [value for value in priors.values() if value is not None]
    pooled = tuple(np.mean([value[i] for value in valid], axis=0) for i in range(2)) if valid else None
    sources = originals(base)
    native_refs = dict(reference_pairs(base))
    scenarios = {f"{name}--{ref}": (name, ref) for name in TARGETS for ref in archive}

    def small(pixels):
        photo = Image.fromarray(pixels)
        photo.thumbnail((256, 256), Image.Resampling.LANCZOS)
        return np.asarray(photo)

    targets = {key: small(value) for key, value in sources.items()}
    snapshots = {}
    for key in sorted((*scenarios, *sources), reverse=reverse):
        if key in scenarios:
            name, ref = scenarios[key]
            other, = set(archive) - {ref}
            target, references, trained = targets[name], basis_inputs[ref], priors[other]
        else:
            target, references, trained = sources[key], native_refs[key], pooled
        snapshots[key] = {}
        for state, reference in references.items():
            frames, trace = predict(target, reference, engine, describe, trained)
            identity = {arm: save(out / f"{key}-{state}-{arm}.png", image) for arm, image in frames.items()}
            snapshots[key][state] = {"sha256": identity, "decision": trace}

    if segmenter is not None:
        segmenter.close()

    def read(key, tag, arm):
        return checked_rgb(out / f"{key}-{tag}-{arm}.png", snapshots[key][tag]["sha256"][arm])

    authored, controls, boards = {}, {}, {}
    for key, original, edited, _, masks, _ in cohort(base):
        desired = finish_spatial(original, edited, STRENGTH)
        authored[key] = {arm: output_metrics(original, desired, {"off": read(key, "unchanged", arm),
                                                                 "on": read(key, "authored", arm)}, masks)
                         for arm in ARMS}
        boards[key] = {"target": original, **{arm: read(key, "authored", arm) for arm in ARMS}, "desired": desired}
    zones = {key: masks for key, _, _, _, masks, _ in cohort(base) if key in TARGETS}
    for key, (name, ref) in sorted(scenarios.items()):
        target = targets[name]
        masks = {label: np.asarray(Image.fromarray(mask).resize(target.shape[1::-1], Image.Resampling.NEAREST))
                 for label, mask in zones[name].items()}
        controls[key] = {}
        for arm in ARMS:
            off = read(key, "white", arm)
            entries = {}
            for phase in ("a", "b"):
                factors = np.array(archive[ref]["scores"][phase]["digital_gains_linear"])
                expected = finish_spatial(target, encoded(linear(target)*factors), STRENGTH)
                light, edit = (read(key, f"{state}-{phase}", arm) for state in ("light", "digital"))
                blocks = {label: {area: measure(frame, target, goal, mask, before) for area, mask in masks.items()}
                          for label, frame, goal, before in (("white", off, target, None), ("light", light, target, None),
                                                            ("digital", edit, expected, None), ("response", edit, expected, off))}
                entries[phase] = {"results": blocks, "gates": {label: passed_image(value) for label, value in blocks.items()}}
            controls[key][arm] = entries
    json_to(out / "evidence.json", {"checkpoint_sha256": engine.checkpoint_sha, "inputs_sha256": PARENT,
                                   "detector_sha256": SEGMENT_SHA if skin_halves else YUNET_SHA, "protocol_sha256": digest(PROTOCOL),
                                   "predictions": dict(sorted(snapshots.items())), "controlled": controls,
                                   "authored": authored, "authored_board_sha256": panel(out / "authored.png", boards)})
    print(f"{monotonic() - start:.2f} seconds", flush=True)


if __name__ == "__main__":
    parser = ArgumentParser(description=__doc__)
    parser.add_argument("base", type=Path)
    parser.add_argument("output", type=Path)
    parser.add_argument("--reverse", action="store_true")
    parser.add_argument("--skin-halves", action="store_true")
    args = parser.parse_args()
    run(args.base, args.output, args.reverse, args.skin_halves)
