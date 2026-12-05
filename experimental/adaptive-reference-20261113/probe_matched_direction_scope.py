"""Check whether gray-image matches can place an existing 13 grade locally."""

from argparse import ArgumentParser
from pathlib import Path
from time import monotonic

import cv2
import numpy as np
import torch

from dense_anchor_model import DenseAnchorModel
from probe_authored_portrait_axis_limits import cohort
from probe_commons_authored_portrait_replay import admit, regions
from probe_grade_images_safety_search import frozen_inputs
from probe_lutbench_shared_look_coverage import measure
from probe_paired_semantic_desaturation import REC709, descriptors
from probe_public_local_intent import CASES as LOCAL_CASES, score
from probe_sage_gallery_colour_replay import CASES as GALLERY_CASES, checked_sources, scored
from probe_signature_portrait_opposed_grades import passed_image
from probe_target_mirror_chroma import checked_json, checked_rgb, digest, json_to, panel, save
from probe_warmth_development_workbench import STRENGTH
from reference_color_app.media import decode_image
from segment import Segmenter
from spatial_render import finish_spatial


LOCAL_SHA = "e7167168924496c359c5bb6f9012ee52419bd988dd9b50bf59ee8d04352e93df"
GALLERY_SHA = "4f5838257df8013159a0bc008b58057fb6feaf172753e783547f38ec673a110e"
AUTHORED_SHA = "a061c5e2883060eecd13d1173cd06109b43bc0648d24d2a492e343f9cdcb4d65"
PROTOCOL = Path(__file__).with_name("matched-direction-scope-protocol.md")
MODES = ("13", "uniform", "match-only", "direction")
PHASES = ("unchanged", "authored")


def patch_colors(pixels, grid):
    height, width = grid
    return cv2.resize(pixels.astype(np.float64), (width, height),
                      interpolation=cv2.INTER_AREA).reshape(-1, 3)


def agreement(grade, reference):
    grade = grade - (grade @ REC709)[:, None]
    reference = reference - (reference @ REC709)[:, None]
    grade_length = np.linalg.norm(grade, axis=1)
    ref_length = np.linalg.norm(reference, axis=1)
    supported = (grade_length >= 1) & (ref_length >= 1)
    cosine = np.zeros_like(grade_length)
    cosine[supported] = np.sum(grade[supported] * reference[supported], axis=1) / (
        grade_length[supported] * ref_length[supported])
    return np.clip(cosine, 0, 1)


def weights(encoder, original, reference, baseline):
    if np.array_equal(original, reference):
        if not np.array_equal(original, baseline):
            raise ValueError("The frozen same-image baseline must preserve the input")
        zeros = np.zeros(original.shape[:2])
        return zeros, zeros
    target_tokens, target_grid = descriptors(encoder, original)
    ref_tokens, ref_grid = descriptors(encoder, reference)
    similarity, nearest = (target_tokens @ ref_tokens.T).max(dim=1)
    confidence = np.clip((similarity.cpu().numpy().astype(np.float64) - .65) / .2, 0, 1)
    target_means = patch_colors(original, target_grid)
    ref_shift = patch_colors(reference, ref_grid)[nearest.cpu().numpy()] - target_means
    grade_shift = patch_colors(baseline, target_grid) - target_means
    direction = confidence * agreement(grade_shift, ref_shift)
    size = (original.shape[1], original.shape[0])
    return tuple(cv2.resize(values.reshape(target_grid), size, interpolation=cv2.INTER_LINEAR)
                 for values in (confidence, direction))


def compose(original, baseline, confidence, direction):
    if original.shape != baseline.shape or confidence.shape != original.shape[:2]:
        raise ValueError("Unexpected grade geometry")
    confidence = np.clip(confidence, 0, 1)
    direction = np.clip(direction, 0, confidence)
    delta = baseline.astype(np.int16) - original
    energy = np.abs(delta).mean(axis=-1)
    budget = float(np.mean(energy * direction))
    uniform_budget = float(energy.mean())
    match_budget = float(np.mean(energy * confidence))
    masks = {
        "uniform": budget / uniform_budget if uniform_budget else 0.,
        "match-only": confidence * (budget / match_budget if match_budget else 0.),
        "direction": direction,
    }
    frames = {"13": baseline}
    planned = {"13": uniform_budget}
    for mode, mask in masks.items():
        weight = mask[..., None] if isinstance(mask, np.ndarray) else mask
        frames[mode] = np.rint(original + delta * weight).astype(np.uint8)
        planned[mode] = float(np.mean(energy * mask))
        np.testing.assert_allclose(planned[mode], budget, rtol=1e-12, atol=1e-12)
    return frames, planned


def sanity():
    delta = np.array([[12., -7., 2.], [12., -7., 2.], [9., 9., 9.]])
    np.testing.assert_allclose(agreement(delta, np.array([delta[0], -delta[1], delta[0]])), [1, 0, 0])
    original = np.full((1, 2, 3), 80, np.uint8)
    baseline = original + np.array([[[16, 0, 0], [8, 0, 0]]], np.uint8)
    frames, _ = compose(original, baseline, np.ones((1, 2)), np.array([[.75, 0.]]))
    np.testing.assert_array_equal(frames["direction"][0, :, 0], [92, 80])
    np.testing.assert_array_equal(frames["uniform"], frames["match-only"])
    frames, _ = compose(original, original, *weights(None, original, original, original))
    for frame in frames.values():
        np.testing.assert_array_equal(frame, original)


def inputs(base, reverse):
    local = base / "public-local-intent-20261205-a"
    gallery = base / "sage-gallery-colour-replay-20261205-b"
    sources = base / "sage-gallery-source-20261205"
    authored = base / "canon-authored-cross-scene-20261204-a"
    local_rows = checked_json(local / "results.json", LOCAL_SHA)["cases"]
    gallery_rows = checked_json(gallery / "results.json", GALLERY_SHA)["cases"]
    authored_rows = checked_json(authored / "evidence.json", AUTHORED_SHA)["cases"]
    source_rows = checked_sources(sources)
    local_tags = list(LOCAL_CASES)
    gallery_tags = list(GALLERY_CASES)
    authored_inputs = list(frozen_inputs(base))
    if reverse:
        local_tags.reverse()
        gallery_tags.reverse()
        authored_inputs.reverse()
    for tag in local_tags:
        hashes = local_rows[tag]["filename_sha256"]
        photos = (checked_rgb(local / tag / f"{name}.png", hashes[name])
                  for name in ("target", "reference", "13-export", "13-same"))
        original, reference, baseline, identity = photos
        yield "local", tag, original, reference, baseline, identity, [
            hashes[name] for name in ("target", "reference", "13-export")]
    for tag in gallery_tags:
        hashes = gallery_rows[tag]["baseline"]["13"]
        pics = [f"{tag}_{role}.jpg" for role in ("content", "reference")]
        original, reference = (decode_image(sources / name) for name in pics)
        baseline, identity = (checked_rgb(gallery / tag / f"13-{name}.png", hashes[name])
                              for name in ("export", "identity"))
        yield "gallery", tag, original, reference, baseline, identity, [
            *(source_rows[name]["sha256"] for name in pics), hashes["export"]]
    for name, target, references in authored_inputs:
        original = decode_image(target)
        for phase in reversed(PHASES) if reverse else PHASES:
            tag = f"{name}-{phase}"
            path = references[phase]
            checksum = authored_rows[name][phase]["png_sha256"]["13"]
            baseline = checked_rgb(authored / f"{tag}-13.png", checksum)
            yield "authored", tag, original, decode_image(path), baseline, None, [
                digest(target), digest(path), checksum]


def predict(base, out, encoder, reverse, start):
    rows = {}
    for group, tag, original, reference, baseline, identity, sources in inputs(base, reverse):
        if monotonic() - start > 240:
            raise TimeoutError("The fixed four-minute budget per run was reached")
        into = out / group / tag
        into.mkdir(parents=True)
        if identity is not None:
            np.testing.assert_array_equal(identity, original)
            identity_frames, _ = compose(original, identity, *weights(encoder, original, original, identity))
            for image in identity_frames.values():
                np.testing.assert_array_equal(image, original)
        frames, planned = compose(original, baseline, *weights(encoder, original, reference, baseline))
        hashes = {name: save(into / f"{name}.png", frame) for name, frame in frames.items()}
        board = panel(into / "compare.png", {tag: {"target": original, **frames}})
        rows[tag] = dict(group=group, input_sha256=sources, files=hashes, board=board,
                         continuous_mae=planned, same_image_verified=identity is not None)
        print(group, tag, flush=True)
    return dict(sorted(rows.items()))


def score_exports(base, out, predictions):
    previous_local = base / "public-local-intent-20261205-a"
    sources = base / "sage-gallery-source-20261205"
    authored = {name: (original, edited, masks) for name, original, edited, _, masks, _ in cohort(base)}
    segmenter = Segmenter()
    results = {}
    try:
        for tag, row in predictions.items():
            group = row["group"]
            checksum = row["input_sha256"][0]
            if group == "local":
                original = checked_rgb(previous_local / tag / "target.png", checksum)
            if group == "gallery":
                original = checked_rgb(sources / f"{tag}_content.jpg", checksum)
            if group == "authored":
                name, phase = tag.rsplit("-", 1)
                original, edited, masks = authored[name]
                truth = finish_spatial(original, edited, STRENGTH) if phase == "authored" else original
            frames = {mode: checked_rgb(out / group / tag / f"{mode}.png", row["files"][mode])
                      for mode in MODES}
            if group == "local":
                metrics = {mode: score(tag, original, frame) for mode, frame in frames.items()}
                joint = {mode: item["effect"] and item["preservation"] for mode, item in metrics.items()}
            if group == "gallery":
                published = decode_image(sources / f"{tag}_result.jpg")
                _, aligned = admit(original, published)
                if aligned:
                    truth = finish_spatial(original, published, STRENGTH)
                    masks = {key: mask for key, mask in regions(segmenter, original).items()
                             if key in ("whole", "face", "pale")}
                    metrics = {mode: scored(frame, original, truth, masks) for mode, frame in frames.items()}
                    joint = {mode: item["joint"] for mode, item in metrics.items()}
                else:
                    metrics, joint = {}, {}
            if group == "authored":
                metrics = {mode: {zone: measure(frame, original, truth, mask) for zone, mask in masks.items()}
                           for mode, frame in frames.items()}
                joint = {mode: passed_image(item) for mode, item in metrics.items()}
            quantized = {mode: float(np.abs(frame.astype(np.int16) - original).mean())
                         for mode, frame in frames.items()}
            results[tag] = dict(joint=joint, metrics=metrics, quantized_mae=quantized)
    finally:
        segmenter.close()
    return results


def decide(predictions, results):
    retained = {}
    for tag in ("trees", "sky"):
        metrics = results[tag]["metrics"]
        retained[tag] = {name: metrics["direction"]["edit_directions"][name] / change
                         for name, change in metrics["13"]["edit_directions"].items()}
    counts = {}
    added, lost_authored = [], []
    for tag, row in results.items():
        group = predictions[tag]["group"]
        joint = row["joint"]
        counts.setdefault(group, dict.fromkeys(MODES, 0))
        if not joint:
            continue
        for mode in MODES:
            counts[group][mode] += int(joint[mode])
        if joint["direction"] and not any(joint[mode] for mode in ("13", "uniform", "match-only")):
            added.append(tag)
        if group == "authored" and joint["13"] and not joint["direction"]:
            lost_authored.append(tag)
    supported = bool(added) and any(min(values.values()) >= .75 for values in retained.values())
    return dict(counts=counts, added_over_all_controls=added, lost_authored=lost_authored,
                retained_fraction=retained, continue_direction_scope=supported and not lost_authored)


def run(base, out, reverse):
    start = monotonic()
    sanity()
    torch.set_num_threads(4)
    torch.backends.cuda.matmul.allow_tf32 = False
    encoder = DenseAnchorModel()
    out.mkdir(parents=True)
    predictions = predict(base, out, encoder, reverse, start)
    json_to(out / "predictions.json", predictions)
    results = score_exports(base, out, predictions)
    decision = decide(predictions, results)
    json_to(out / "results.json", dict(protocol_sha256=digest(PROTOCOL), model=encoder.provenance,
                                      source_reports=[LOCAL_SHA, GALLERY_SHA, AUTHORED_SHA],
                                      predictions=predictions, cases=results, decision=decision))
    if monotonic() - start > 240:
        raise TimeoutError("Scoring exceeded the fixed four-minute budget")
    print(decision, flush=True)
    print(f"Elapsed {monotonic() - start:.2f}s", flush=True)


if __name__ == "__main__":
    parser = ArgumentParser(description=__doc__)
    parser.add_argument("base", type=Path)
    parser.add_argument("out", type=Path)
    parser.add_argument("--reverse", action="store_true")
    args = parser.parse_args()
    run(args.base, args.out, args.reverse)
